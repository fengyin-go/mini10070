"""履行期限领域服务：日期必须先后有序，标记临期会生成一条待发送的签署提醒。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class TermService(BaseModuleService):
    MODULE = "term"
    ENTITY = "履行期限"
    OPERATION_TERM = "开始履行"
    ACTOR_FIELD = "责任人"
    LIST_FIELDS = ["期限编号", "合同编号", "履行事项", "开始日期", "到期日期", "责任人", "备注"]
    REQUIRED_FIELDS = ["期限编号", "合同编号", "履行事项", "开始日期", "到期日期"]
    STATUS_ORDER = ["未开始", "履行中", "临期", "已到期"]
    ACTION_RULES = {"开始履行": "履行中", "标记临期": "临期", "标记到期": "已到期"}
    ACTION_FROM = {
        "开始履行": ("未开始",),
        "标记临期": ("履行中",),
        "标记到期": ("履行中", "临期"),
    }
    TERMINAL_STATUSES = ("已到期",)
    NEGATIVE_ACTIONS = []

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "期限编号")
        if not domain.serial_ok(number, self.MODULE):
            return "期限编号须为 TERM-年份-四位流水"
        if store.find_by(self.MODULE, "期限编号", number):
            return "期限编号已经存在，不能重复登记"
        if store.find_by("contract", "合同编号", domain.text_of(values, "合同编号")) is None:
            return "合同编号未在合同登记中出现"
        start = domain.parse_date(domain.text_of(values, "开始日期"))
        end = domain.parse_date(domain.text_of(values, "到期日期"))
        if start is None or end is None:
            return "开始日期与到期日期都必须是 YYYY-MM-DD"
        if end <= start:
            return "到期日期必须晚于开始日期"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        contract = self.contract_of(entry)
        if contract is None:
            return "期限所属合同已不存在"
        if action == "开始履行" and contract.get("status") not in ("已签署", "已归档"):
            return f"合同当前为「{contract.get('status')}」，签署之后才能开始履行"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "标记临期":
            store.append(
                "signremind",
                {
                    "提醒编号": domain.new_serial("signremind", store.rows("signremind")),
                    "合同编号": entry.get("合同编号"),
                    "提醒对象": entry.get("责任人") or "经办人",
                    "提醒时间": entry.get("到期日期"),
                    "提醒方式": "临期提醒",
                    "响应结论": "",
                    "备注": f"履行事项 {entry.get('履行事项')} 临期",
                    "status": "待发送",
                    "pending": True,
                    "abnormal": False,
                },
            )
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "开始履行": f"履行事项 {entry.get('履行事项')} 开始履行",
                "标记临期": "期限临期，已生成待发送提醒",
                "标记到期": "期限已到期",
            }[action],
            key_parts=(entry.get("期限编号"), entry.get("到期日期")),
        )
