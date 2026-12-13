"""条款模板领域服务：同一条款类型只能有一个启用模板，停用前要清空在办条款。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class TemplateService(BaseModuleService):
    MODULE = "template"
    ENTITY = "条款模板"
    OPERATION_TERM = "启用模板"
    ACTOR_FIELD = "维护人"
    CONTRACT_FIELD = ""
    LIST_FIELDS = ["模板编号", "模板名称", "条款类型", "标准表述", "维护人", "启用状态", "备注"]
    REQUIRED_FIELDS = ["模板编号", "模板名称", "条款类型", "标准表述"]
    STATUS_ORDER = ["待启用", "已启用", "已停用", "已替代"]
    ACTION_RULES = {"启用模板": "已启用", "停用模板": "已停用", "替代模板": "已替代"}
    ACTION_FROM = {
        "启用模板": ("待启用", "已停用"),
        "停用模板": ("已启用",),
        "替代模板": ("已启用",),
    }
    TERMINAL_STATUSES = ("已替代",)
    NEGATIVE_ACTIONS = ["停用模板"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "模板编号")
        if not domain.serial_ok(number, self.MODULE):
            return "模板编号须为 TEMP-年份-四位流水"
        if store.find_by(self.MODULE, "模板编号", number):
            return "模板编号已经存在，不能重复登记"
        clause_type = domain.text_of(values, "条款类型")
        if clause_type not in domain.CLAUSE_TYPES:
            return "条款类型必须是约定的六类条款之一"
        if len(domain.text_of(values, "标准表述")) < 10:
            return "标准表述至少要 10 个字，模板才能作为比对依据"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        clause_type = entry.get("条款类型")
        if action == "启用模板":
            clash = [
                row
                for row in store.rows(self.MODULE)
                if row.get("条款类型") == clause_type
                and row.get("status") == "已启用"
                and row.get("id") != entry.get("id")
            ]
            if clash:
                return f"条款类型「{clause_type}」已经有一个启用中的模板，先停用它"
            return ""
        if action == "停用模板":
            open_clauses = [
                row
                for row in store.rows("clause")
                if row.get("条款类型") == clause_type and row.get("status") == "待标注"
            ]
            if open_clauses:
                return f"仍有 {len(open_clauses)} 条待标注条款引用该类型，停用会让它们无处归属"
            return ""
        if action == "替代模板":
            target = domain.text_of(values, "替代模板编号")
            if not target:
                return "替代模板需要填写替代模板编号"
            successor = store.find_by(self.MODULE, "模板编号", target)
            if successor is None:
                return "替代模板编号不存在"
            if successor.get("条款类型") != clause_type:
                return "替代模板的条款类型必须与被替代模板一致"
            if successor.get("status") != "已启用":
                return "替代模板必须已经启用"
            if successor.get("id") == entry.get("id"):
                return "模板不能替代自己"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "替代模板":
            entry["替代模板编号"] = domain.text_of(values, "替代模板编号")
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "启用模板": "模板已启用，可供条款抽取引用",
                "停用模板": "模板已停用",
                "替代模板": f"模板由 {entry.get('替代模板编号')} 替代",
            }[action],
            key_parts=(entry.get("模板编号"), entry.get("替代模板编号", "")),
        )
