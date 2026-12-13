"""法务意见领域服务：出具前要有未决风险，采纳后生成待审批的变更记录。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class OpinionService(BaseModuleService):
    MODULE = "opinion"
    ENTITY = "意见单"
    OPERATION_TERM = "出具意见"
    ACTOR_FIELD = "出具人"
    LIST_FIELDS = ["意见编号", "合同编号", "意见类型", "意见内容", "出具人", "出具时间", "备注"]
    REQUIRED_FIELDS = ["意见编号", "合同编号", "意见类型", "意见内容"]
    STATUS_ORDER = ["草稿", "已出具", "已采纳", "已驳回"]
    ACTION_RULES = {"出具意见": "已出具", "采纳意见": "已采纳", "驳回意见": "已驳回"}
    ACTION_FROM = {
        "出具意见": ("草稿",),
        "采纳意见": ("已出具",),
        "驳回意见": ("已出具",),
    }
    TERMINAL_STATUSES = ("已驳回",)
    NEGATIVE_ACTIONS = ["驳回意见"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "意见编号")
        if not domain.serial_ok(number, self.MODULE):
            return "意见编号须为 OPIN-年份-四位流水"
        if store.find_by(self.MODULE, "意见编号", number):
            return "意见编号已经存在，不能重复登记"
        if store.find_by("contract", "合同编号", domain.text_of(values, "合同编号")) is None:
            return "合同编号未在合同登记中出现"
        if len(domain.text_of(values, "意见内容")) < 10:
            return "意见内容至少要 10 个字，才能作为修订依据"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        contract = self.contract_of(entry)
        if contract is None:
            return "意见单所属合同已不存在"
        if action == "出具意见":
            if contract.get("status") not in ("草稿", "审阅中"):
                return f"合同当前为「{contract.get('status')}」，不再出具新的法务意见"
            clauses = store.find_all("clause", "合同编号", entry.get("合同编号"))
            numbers = {row.get("条款编号") for row in clauses}
            pending = [
                row
                for row in store.rows("risk")
                if row.get("条款编号") in numbers and row.get("status") == "待确认"
            ]
            if not pending and not contract.get("需加审"):
                return "合同没有待确认的风险标注，也不需要加审，不能出具意见"
            return ""
        if action == "采纳意见":
            if contract.get("status") == "已归档":
                return "合同已归档，意见不能再被采纳"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "出具意见":
            entry["出具时间"] = domain.today()
        if action == "采纳意见":
            store.append(
                "changerec",
                {
                    "变更编号": domain.new_serial("changerec", store.rows("changerec")),
                    "合同编号": entry.get("合同编号"),
                    "变更条款": domain.text_of(values, "变更条款") or entry.get("意见类型"),
                    "变更原因": f"采纳法务意见 {entry.get('意见编号')}",
                    "提出方": entry.get("出具人") or "法务",
                    "审批结论": "",
                    "备注": "采纳意见后自动生成的变更申请",
                    "status": "待审批",
                    "pending": True,
                    "abnormal": False,
                },
            )
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "出具意见": "法务意见已出具",
                "采纳意见": "意见已采纳并生成变更申请",
                "驳回意见": "意见已驳回",
            }[action],
            key_parts=(entry.get("意见编号"),),
        )
