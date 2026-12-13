"""审阅日志领域服务：其他模块每次生效动作都写一条可回查的回执，审计在这里收口。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


def append_receipt(
    *,
    contract_no: str,
    action: str,
    actor: str,
    conclusion: str,
    remark: str,
    key: str,
) -> dict[str, Any] | None:
    """把一次生效的业务动作写成待审计的审阅日志；同一幂等键只写一条。"""
    rows = store.rows("auditlog")
    if key and any(row.get("幂等键") == key for row in rows):
        return None
    entry = {
        "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
        "日志编号": domain.new_serial("auditlog", rows),
        "合同编号": contract_no,
        "审阅动作": action,
        "操作人": actor,
        "操作时间": domain.today(),
        "审阅结论": conclusion,
        "备注": remark,
        "幂等键": key,
        "status": "待审计",
        "pending": True,
        "abnormal": False,
    }
    rows.append(entry)
    return entry


class AuditlogService(BaseModuleService):
    MODULE = "auditlog"
    ENTITY = "审阅日志"
    OPERATION_TERM = "完成审计"
    ACTOR_FIELD = "操作人"
    LIST_FIELDS = ["日志编号", "合同编号", "审阅动作", "操作人", "操作时间", "审阅结论", "备注"]
    REQUIRED_FIELDS = ["日志编号", "合同编号", "审阅动作"]
    STATUS_ORDER = ["待审计", "已审计", "已标记", "已归档"]
    ACTION_RULES = {"完成审计": "已审计", "标记问题": "已标记", "归档日志": "已归档"}
    ACTION_FROM = {
        "完成审计": ("待审计",),
        "标记问题": ("待审计", "已审计"),
        "归档日志": ("已审计", "已标记"),
    }
    TERMINAL_STATUSES = ("已归档",)
    NEGATIVE_ACTIONS = ["标记问题"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "日志编号")
        if not domain.serial_ok(number, self.MODULE):
            return "日志编号须为 AUDI-年份-四位流水"
        if store.find_by(self.MODULE, "日志编号", number):
            return "日志编号已经存在，不能重复登记"
        if store.find_by("contract", "合同编号", domain.text_of(values, "合同编号")) is None:
            return "合同编号未在合同登记中出现"
        if domain.parse_date(domain.text_of(values, "操作时间")) is None:
            return "操作时间须为 YYYY-MM-DD"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        if action == "标记问题" and not domain.text_of(values, "整改要求"):
            return "标记问题需要填写整改要求"
        if action == "归档日志" and entry.get("status") == "已标记":
            if not domain.text_of(values, "整改结论"):
                return "已标记的问题日志归档前需要填写整改结论"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "标记问题":
            entry["整改要求"] = domain.text_of(values, "整改要求")
        if action == "归档日志" and domain.text_of(values, "整改结论"):
            entry["整改结论"] = domain.text_of(values, "整改结论")
