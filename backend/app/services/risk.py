"""风险标注领域服务：改判结果会写成标注样本，回到下一次抽取的检索语料。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class RiskService(BaseModuleService):
    MODULE = "risk"
    ENTITY = "风险标注"
    OPERATION_TERM = "确认标注"
    ACTOR_FIELD = "标注人"
    CONTRACT_FIELD = "条款编号"
    LIST_FIELDS = ["标注编号", "条款编号", "风险等级", "风险说明", "标注人", "标注时间", "备注"]
    REQUIRED_FIELDS = ["标注编号", "条款编号", "风险等级"]
    STATUS_ORDER = ["待确认", "已确认", "已改判", "已忽略"]
    ACTION_RULES = {"确认标注": "已确认", "改判标注": "已改判", "忽略标注": "已忽略"}
    ACTION_FROM = {
        "确认标注": ("待确认",),
        "改判标注": ("待确认", "已确认"),
        "忽略标注": ("待确认",),
    }
    TERMINAL_STATUSES = ("已忽略",)
    NEGATIVE_ACTIONS = ["忽略标注"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "标注编号")
        if not domain.serial_ok(number, self.MODULE):
            return "标注编号须为 RISK-年份-四位流水"
        if store.find_by(self.MODULE, "标注编号", number):
            return "标注编号已经存在，不能重复登记"
        if store.find_by("clause", "条款编号", domain.text_of(values, "条款编号")) is None:
            return "条款编号未在条款抽取中出现"
        if domain.text_of(values, "风险等级") not in domain.RISK_LEVELS:
            return "风险等级必须是高、中、低之一"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        clause = store.find_by("clause", "条款编号", entry.get("条款编号"))
        if clause is None:
            return "标注对应的条款已不存在，无法继续处理"
        if clause.get("status") == "已作废":
            return "条款已作废，标注不能再处理"
        if action == "改判标注":
            level = domain.text_of(values, "风险等级")
            if level not in domain.RISK_LEVELS:
                return "改判需要填写改判后的风险等级（高、中、低）"
            if level == str(entry.get("风险等级") or ""):
                return "改判后的风险等级与原等级相同，不需要改判"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        clause = store.find_by("clause", "条款编号", entry.get("条款编号"))
        if action == "改判标注":
            level = domain.text_of(values, "风险等级")
            entry["原风险等级"] = entry.get("风险等级")
            entry["风险等级"] = level
            entry["改判理由"] = domain.text_of(values, "改判理由")
            store.append(
                "labelsample",
                {
                    "样本编号": domain.new_serial("labelsample", store.rows("labelsample")),
                    "条款类型": clause.get("条款类型") if clause else "",
                    "样本原文": clause.get("条款原文") if clause else "",
                    "标注结论": level,
                    "标注人": entry.get("标注人") or "系统",
                    "标注时间": domain.today(),
                    "备注": f"由标注 {entry.get('标注编号')} 改判回流",
                    "status": "已标注",
                    "pending": True,
                    "abnormal": False,
                },
            )
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "确认标注": f"风险等级 {entry.get('风险等级')} 已确认",
                "改判标注": f"风险等级改判为 {entry.get('风险等级')}，结论已回流为标注样本",
                "忽略标注": "标注已忽略",
            }[action],
            key_parts=(entry.get("标注编号"), entry.get("风险等级")),
        )
