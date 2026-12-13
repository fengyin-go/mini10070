"""审查规则领域服务：同一规则名称只能启用一条，替代必须指向已启用的新规则。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class RuleService(BaseModuleService):
    MODULE = "rule"
    ENTITY = "审查规则"
    OPERATION_TERM = "启用规则"
    ACTOR_FIELD = "维护人"
    CONTRACT_FIELD = ""
    LIST_FIELDS = ["规则编号", "规则名称", "触发条件", "风险等级", "维护人", "启用状态", "备注"]
    REQUIRED_FIELDS = ["规则编号", "规则名称", "触发条件", "风险等级"]
    STATUS_ORDER = ["待启用", "已启用", "已停用", "已替代"]
    ACTION_RULES = {"启用规则": "已启用", "停用规则": "已停用", "替代规则": "已替代"}
    ACTION_FROM = {
        "启用规则": ("待启用", "已停用"),
        "停用规则": ("已启用",),
        "替代规则": ("已启用",),
    }
    TERMINAL_STATUSES = ("已替代",)
    NEGATIVE_ACTIONS = ["停用规则"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "规则编号")
        if not domain.serial_ok(number, self.MODULE):
            return "规则编号须为 RULE-年份-四位流水"
        if store.find_by(self.MODULE, "规则编号", number):
            return "规则编号已经存在，不能重复登记"
        if domain.text_of(values, "风险等级") not in domain.RISK_LEVELS:
            return "风险等级必须是高、中、低之一"
        keywords = [
            part.strip()
            for part in domain.text_of(values, "触发条件").split("|")
            if part.strip()
        ]
        if not keywords:
            return "触发条件至少要有一个关键词，多个关键词用 | 分隔"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        if action == "启用规则":
            clash = [
                row
                for row in store.rows(self.MODULE)
                if row.get("规则名称") == entry.get("规则名称")
                and row.get("status") == "已启用"
                and row.get("id") != entry.get("id")
            ]
            if clash:
                return "同名规则已经有一条在启用，同一结论不能由两条规则同时给出"
            return ""
        if action == "替代规则":
            target = domain.text_of(values, "替代规则编号")
            if not target:
                return "替代规则需要填写替代规则编号"
            successor = store.find_by(self.MODULE, "规则编号", target)
            if successor is None:
                return "替代规则编号不存在"
            if successor.get("status") != "已启用":
                return "替代规则必须已经启用"
            if successor.get("规则名称") == entry.get("规则名称"):
                return "替代规则的名称不能与被替代规则相同"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "替代规则":
            entry["替代规则编号"] = domain.text_of(values, "替代规则编号")
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "启用规则": "规则已启用，参与条款风险判定",
                "停用规则": "规则已停用，不再参与判定",
                "替代规则": f"规则由 {entry.get('替代规则编号')} 替代",
            }[action],
            key_parts=(entry.get("规则编号"), entry.get("替代规则编号", "")),
        )
