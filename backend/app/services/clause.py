"""条款抽取领域服务：登记时绑定合同与模板类型，提交标注时跑本机分类并写下游。

「提交标注」是本应用里把模型结果落到业务台账的入口：分类器给出建议类型、相近
样本和置信度；规则命中决定风险等级；置信度不足时生成复核单；已复核条款中相似
度最高的一条写成相似条款记录。这些写入与条款状态迁移处在同一个写事务里。
"""

from __future__ import annotations

from typing import Any

from app import clause_classifier, domain
from app.services.base import BaseModuleService
from app.store import store

LEVEL_ORDER = {"高": 3, "中": 2, "低": 1}


def enabled_clause_types() -> set[str]:
    return {
        str(row.get("条款类型"))
        for row in store.rows("template")
        if row.get("status") == "已启用"
    }


def feedback_samples() -> list[dict]:
    """已经带结论的标注样本；它们会作为下一次抽取的检索语料。"""
    return [
        row
        for row in store.rows("labelsample")
        if row.get("status") in ("已标注", "已入集")
    ]


def rule_level(text: str) -> str | None:
    """按已启用审查规则判定风险等级；触发条件是「|」分隔的关键词，命中任意一个即触发。"""
    best: str | None = None
    for rule in store.rows("rule"):
        if rule.get("status") != "已启用":
            continue
        keywords = [
            part.strip()
            for part in str(rule.get("触发条件") or "").split("|")
            if part.strip()
        ]
        if not keywords or not any(word in text for word in keywords):
            continue
        level = str(rule.get("风险等级") or "").strip()
        if level in LEVEL_ORDER and (best is None or LEVEL_ORDER[level] > LEVEL_ORDER[best]):
            best = level
    return best


def closest_reviewed_clause(entry: dict[str, Any]):
    """在已复核条款里找与当前条款最相近的一条，作为相似条款的对比对象。"""
    text = str(entry.get("条款原文") or "")
    candidates = [
        row
        for row in store.rows("clause")
        if row.get("status") == "已复核" and row.get("id") != entry.get("id")
    ]
    corpus = {
        str(row.get("条款原文")): str(row.get("条款编号"))
        for row in candidates
        if row.get("条款原文")
    }
    ranked = clause_classifier.neighbours(text, corpus, limit=1)
    if not ranked:
        return None, 0.0
    number = ranked[0]["label"]
    peer = next((row for row in candidates if str(row.get("条款编号")) == number), None)
    return peer, ranked[0]["score"]


def difference_summary(left: dict[str, Any], right: dict[str, Any]) -> str:
    left_type = str(left.get("条款类型") or "")
    right_type = str(right.get("条款类型") or "")
    if left_type != right_type:
        return f"类型不同：本条为{left_type}，对比条款为{right_type}"
    gap = abs(len(str(left.get("条款原文") or "")) - len(str(right.get("条款原文") or "")))
    return f"类型相同，原文长度相差 {gap} 字"


class ClauseService(BaseModuleService):
    MODULE = "clause"
    ENTITY = "条款"
    OPERATION_TERM = "提交标注"
    ACTOR_FIELD = "抽取人"
    LIST_FIELDS = ["条款编号", "合同编号", "条款类型", "条款原文", "所在位置", "抽取人", "备注"]
    REQUIRED_FIELDS = ["条款编号", "合同编号", "条款原文"]
    STATUS_ORDER = ["待标注", "已标注", "已复核", "已作废"]
    ACTION_RULES = {"提交标注": "已标注", "完成复核": "已复核", "作废条款": "已作废"}
    ACTION_FROM = {
        "提交标注": ("待标注",),
        "完成复核": ("已标注",),
        "作废条款": ("待标注", "已标注"),
    }
    TERMINAL_STATUSES = ("已作废",)
    NEGATIVE_ACTIONS = ["作废条款"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "条款编号")
        if not domain.serial_ok(number, self.MODULE):
            return "条款编号须为 CLAU-年份-四位流水"
        if store.find_by(self.MODULE, "条款编号", number):
            return "条款编号已经登记过，不能重复抽取"
        contract = store.find_by("contract", "合同编号", domain.text_of(values, "合同编号"))
        if contract is None:
            return "合同编号未在合同登记中出现"
        if contract.get("status") != "审阅中":
            return f"合同当前为「{contract.get('status')}」，只有审阅中的合同才能抽取条款"
        if len(domain.text_of(values, "条款原文")) < 8:
            return "条款原文至少要 8 个字，分类器才能给出可核对的建议"
        declared = domain.text_of(values, "条款类型")
        if declared and declared not in enabled_clause_types():
            return "条款类型不在已启用模板的条款类型里，先启用对应模板"
        return ""

    def after_create(self, entry: dict[str, Any]) -> None:
        self.write_receipt(entry=entry, action="登记", conclusion="条款已抽取，等待标注")

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        contract = self.contract_of(entry)
        if action == "提交标注":
            if contract is None:
                return "条款所属合同已不存在，无法提交标注"
            if contract.get("status") != "审阅中":
                return f"合同当前为「{contract.get('status')}」，审阅结束后不再接受新的标注"
            if not str(entry.get("条款原文") or "").strip():
                return "条款原文为空，无法标注"
            return ""
        if action == "完成复核":
            reviews = store.find_all("review", "条款编号", entry.get("条款编号"))
            if not any(row.get("status") in ("已复核", "已改判") for row in reviews):
                return "还没有已复核或已改判的复核单，条款不能完成复核"
            return ""
        if action == "作废条款":
            quoted = [
                row
                for row in store.find_all("similar", "条款编号", entry.get("条款编号"))
                if row.get("status") == "已引用"
            ]
            if quoted:
                return "已有相似条款引用了本条款，作废前需要先撤销引用"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "提交标注":
            self.annotate(entry)
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "提交标注": "条款已标注，分类结果与下游记录同时生效",
                "完成复核": "条款完成复核",
                "作废条款": "条款已作废",
            }[action],
        )

    def annotate(self, entry: dict[str, Any]) -> None:
        """跑本机分类并把结果写成风险标注、相似条款和复核单。"""
        text = str(entry.get("条款原文") or "")
        advice = clause_classifier.suggest(text, feedback_samples())
        entry["建议类型"] = advice["suggested"] or ""
        entry["置信度"] = advice["score"]
        entry["相近样本"] = advice["example"] or ""
        if not str(entry.get("条款类型") or "").strip():
            entry["条款类型"] = advice["suggested"] or "待人工判定"
        level = rule_level(text) or ("中" if advice["needs_review"] else "低")
        store.append(
            "risk",
            {
                "标注编号": domain.new_serial("risk", store.rows("risk")),
                "条款编号": entry.get("条款编号"),
                "风险等级": level,
                "风险说明": (
                    f"分类建议 {advice['suggested'] or '待人工判定'}，"
                    f"置信度 {advice['score']}"
                ),
                "标注人": entry.get("抽取人") or "系统",
                "标注时间": domain.today(),
                "备注": "提交标注时自动生成",
                "status": "待确认",
                "pending": True,
                "abnormal": level == "高",
            },
        )
        peer, score = closest_reviewed_clause(entry)
        if peer is not None:
            store.append(
                "similar",
                {
                    "相似编号": domain.new_serial("similar", store.rows("similar")),
                    "条款编号": entry.get("条款编号"),
                    "对比条款": peer.get("条款编号"),
                    "相似度": score,
                    "差异摘要": difference_summary(entry, peer),
                    "引用状态": "待确认",
                    "备注": "提交标注时按相近样本自动生成",
                    "status": "待确认",
                    "pending": True,
                    "abnormal": False,
                },
            )
        if advice["needs_review"]:
            store.append(
                "review",
                {
                    "复核单号": domain.new_serial("review", store.rows("review")),
                    "条款编号": entry.get("条款编号"),
                    "复核人": "",
                    "复核结论": "",
                    "复核理由": f"分类置信度 {advice['score']} 不足，需要人工判定条款类型",
                    "复核时间": "",
                    "备注": "低置信度条款转人工复核",
                    "status": "待复核",
                    "pending": True,
                    "abnormal": True,
                },
            )
