"""法务复核领域服务：复核结论写回条款与标注样本，退回时把条款打回待标注。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class ReviewService(BaseModuleService):
    MODULE = "review"
    ENTITY = "复核单"
    OPERATION_TERM = "提交复核"
    ACTOR_FIELD = "复核人"
    CONTRACT_FIELD = "条款编号"
    LIST_FIELDS = ["复核单号", "条款编号", "复核人", "复核结论", "复核理由", "复核时间", "备注"]
    REQUIRED_FIELDS = ["复核单号", "条款编号", "复核人"]
    STATUS_ORDER = ["待复核", "已复核", "已改判", "已退回"]
    ACTION_RULES = {"提交复核": "已复核", "登记改判": "已改判", "退回复核": "已退回"}
    ACTION_FROM = {
        "提交复核": ("待复核",),
        "登记改判": ("待复核",),
        "退回复核": ("待复核",),
    }
    TERMINAL_STATUSES = ("已退回",)
    NEGATIVE_ACTIONS = ["退回复核"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "复核单号")
        if not domain.serial_ok(number, self.MODULE):
            return "复核单号须为 REVI-年份-四位流水"
        if store.find_by(self.MODULE, "复核单号", number):
            return "复核单号已经存在，不能重复登记"
        if store.find_by("clause", "条款编号", domain.text_of(values, "条款编号")) is None:
            return "条款编号未在条款抽取中出现"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        clause = store.find_by("clause", "条款编号", entry.get("条款编号"))
        if clause is None:
            return "复核单对应的条款已不存在"
        if clause.get("status") == "已作废":
            return "条款已作废，复核单不能再处理"
        if action in ("提交复核", "登记改判"):
            conclusion = domain.text_of(values, "复核结论")
            if not conclusion:
                return "复核需要填写复核结论"
            if action == "登记改判" and conclusion == str(entry.get("复核结论") or ""):
                return "改判结论与原结论相同，不需要登记改判"
        if action == "退回复核" and not domain.text_of(values, "退回理由"):
            return "退回需要填写退回理由"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        clause = store.find_by("clause", "条款编号", entry.get("条款编号"))
        conclusion = domain.text_of(values, "复核结论")
        if action == "退回复核":
            entry["退回理由"] = domain.text_of(values, "退回理由")
            if clause is not None:
                clause["status"] = "待标注"
                clause["pending"] = True
                clause["abnormal"] = True
        else:
            entry["复核结论"] = conclusion
            entry["复核时间"] = domain.today()
            if clause is not None:
                clause["复核结论"] = conclusion
                if action == "登记改判":
                    clause["条款类型"] = conclusion
                    for mark in store.find_all("risk", "条款编号", entry.get("条款编号")):
                        if mark.get("status") in ("待确认", "已确认"):
                            mark["status"] = "已改判"
                            mark["风险等级"] = conclusion if conclusion in domain.RISK_LEVELS else mark.get("风险等级")
                            mark["pending"] = False
            store.append(
                "labelsample",
                {
                    "样本编号": domain.new_serial("labelsample", store.rows("labelsample")),
                    "条款类型": clause.get("条款类型") if clause else "",
                    "样本原文": clause.get("条款原文") if clause else "",
                    "标注结论": conclusion,
                    "标注人": entry.get("复核人") or "系统",
                    "标注时间": domain.today(),
                    "备注": f"由复核单 {entry.get('复核单号')} 回流",
                    "status": "已标注",
                    "pending": True,
                    "abnormal": False,
                },
            )
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "提交复核": f"复核结论 {entry.get('复核结论')} 已生效并回流为标注样本",
                "登记改判": f"复核改判为 {entry.get('复核结论')}，条款类型同步改写",
                "退回复核": "复核单退回，条款回到待标注",
            }[action],
            key_parts=(entry.get("复核单号"), entry.get("复核结论", "")),
        )
