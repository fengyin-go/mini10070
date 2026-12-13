"""条款分拣：本机分类建议、相近样本、低置信度转人工复核，复核结论回流为标注样本。

预测不调用任何外部模型。语料 = 内置条款类型样例 + 标注样本台账里已标注和已入集
的样本；人工复核把结论写回标注样本台账，下一次预测就会把它当成新的标签样本。
预测记录存在独立的分拣库里，回流写在业务台账里，两边不在同一个事务内。
"""

from __future__ import annotations

from contextlib import closing
import os
from pathlib import Path
import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import clause_classifier, domain
from app.store import store

router = APIRouter(prefix="/api/triage", tags=["条款分拣"])


class Input(BaseModel):
    text: str = Field(min_length=2, max_length=1500, pattern=r"\S")
    clause_number: str | None = None


class Review(BaseModel):
    label: str
    reason: str | None = None


def connect():
    path = Path(os.environ.get("TRIAGE_DB", "runtime/triage.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute(
        "CREATE TABLE IF NOT EXISTS prediction (id INTEGER PRIMARY KEY, text TEXT NOT NULL,"
        " suggested TEXT, score REAL, example TEXT, reviewed TEXT, clause_no TEXT)"
    )
    return db


def feedback_samples() -> list[dict[str, Any]]:
    from app.services.clause import feedback_samples as samples

    return samples()


@router.post("/predict")
def predict(item: Input):
    text = item.text.strip()
    if len(text) < 2:
        raise HTTPException(422, "请至少输入两个字符")
    advice = clause_classifier.suggest(text, feedback_samples())
    review_ticket = None
    if item.clause_number and advice["needs_review"]:
        clause = store.find_by("clause", "条款编号", item.clause_number)
        if clause is not None:
            with store.transact():
                review_ticket = store.append(
                    "review",
                    {
                        "复核单号": domain.new_serial("review", store.rows("review")),
                        "条款编号": item.clause_number,
                        "复核人": "",
                        "复核结论": "",
                        "复核理由": f"分类置信度 {advice['score']} 不足，需要人工判定条款类型",
                        "复核时间": "",
                        "备注": "分拣入口转人工",
                        "status": "待复核",
                        "pending": True,
                        "abnormal": True,
                    },
                )
    with closing(connect()) as db, db:
        cursor = db.execute(
            "INSERT INTO prediction(text,suggested,score,example,clause_no) VALUES(?,?,?,?,?)",
            (text, advice["suggested"], advice["score"], advice["example"], item.clause_number),
        )
        return dict(
            id=cursor.lastrowid,
            text=text,
            suggested=advice["suggested"],
            score=advice["score"],
            example=advice["example"],
            needs_review=advice["needs_review"],
            neighbours=advice["neighbours"],
            corpus_size=advice["corpus_size"],
            review_ticket=review_ticket["复核单号"] if review_ticket else None,
            reviewed=None,
        )


@router.get("/recent")
def recent():
    samples = feedback_samples()
    with closing(connect()) as db:
        return {
            "labels": list(clause_classifier.BUILTIN_SAMPLES),
            "corpus_size": len(clause_classifier.build_corpus(samples)),
            "feedback_samples": len(samples),
            "items": [
                dict(row)
                for row in db.execute("SELECT * FROM prediction ORDER BY id DESC LIMIT 25")
            ],
        }


@router.post("/{item_id}/review")
def review(item_id: int, item: Review):
    if item.label not in clause_classifier.BUILTIN_SAMPLES:
        raise HTTPException(422, "未知条款类型")
    with closing(connect()) as db, db:
        row = db.execute("SELECT * FROM prediction WHERE id=?", (item_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "预测记录不存在")
        db.execute(
            "UPDATE prediction SET reviewed=? WHERE id=?", (item.label, item_id)
        )
        text = row["text"]
        clause_no = row["clause_no"]
    clause = store.find_by("clause", "条款编号", clause_no) if clause_no else None
    with store.transact():
        sample = store.append(
            "labelsample",
            {
                "样本编号": domain.new_serial("labelsample", store.rows("labelsample")),
                "条款类型": item.label,
                "样本原文": text,
                "标注结论": item.label,
                "标注人": "分拣复核",
                "标注时间": domain.today(),
                "备注": f"由预测 {item_id} 复核回流",
                "status": "已标注",
                "pending": True,
                "abnormal": False,
            },
        )
        if clause is not None:
            clause["条款类型"] = item.label
            clause["复核结论"] = item.label
    return dict(id=item_id, reviewed=item.label, sample_number=sample["样本编号"])
