"""签署提醒领域服务：提醒只能发给在办合同，响应结论会回写到合同回执。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class SignremindService(BaseModuleService):
    MODULE = "signremind"
    ENTITY = "签署提醒"
    OPERATION_TERM = "发送提醒"
    ACTOR_FIELD = "提醒对象"
    LIST_FIELDS = ["提醒编号", "合同编号", "提醒对象", "提醒时间", "提醒方式", "响应结论", "备注"]
    REQUIRED_FIELDS = ["提醒编号", "合同编号", "提醒对象", "提醒时间"]
    STATUS_ORDER = ["待发送", "已发送", "已响应", "已忽略"]
    ACTION_RULES = {"发送提醒": "已发送", "登记响应": "已响应", "忽略提醒": "已忽略"}
    ACTION_FROM = {
        "发送提醒": ("待发送",),
        "登记响应": ("已发送",),
        "忽略提醒": ("待发送", "已发送"),
    }
    TERMINAL_STATUSES = ("已忽略",)
    NEGATIVE_ACTIONS = ["忽略提醒"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "提醒编号")
        if not domain.serial_ok(number, self.MODULE):
            return "提醒编号须为 SIGN-年份-四位流水"
        if store.find_by(self.MODULE, "提醒编号", number):
            return "提醒编号已经存在，不能重复登记"
        if store.find_by("contract", "合同编号", domain.text_of(values, "合同编号")) is None:
            return "合同编号未在合同登记中出现"
        if domain.parse_date(domain.text_of(values, "提醒时间")) is None:
            return "提醒时间须为 YYYY-MM-DD"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        contract = self.contract_of(entry)
        if contract is None:
            return "提醒所属合同已不存在"
        if action == "发送提醒":
            if contract.get("status") not in ("审阅中", "已签署"):
                return f"合同当前为「{contract.get('status')}」，不在签署提醒范围内"
            return ""
        if action == "登记响应":
            if not domain.text_of(values, "响应结论"):
                return "登记响应需要填写响应结论"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "登记响应":
            entry["响应结论"] = domain.text_of(values, "响应结论")
            contract = self.contract_of(entry)
            if contract is not None:
                contract["最近提醒响应"] = entry.get("响应结论")
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "发送提醒": f"提醒已发送给 {entry.get('提醒对象')}",
                "登记响应": f"提醒响应：{entry.get('响应结论')}",
                "忽略提醒": "提醒已忽略",
            }[action],
            key_parts=(entry.get("提醒编号"), entry.get("响应结论", "")),
        )
