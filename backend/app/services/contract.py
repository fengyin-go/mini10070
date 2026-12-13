"""合同登记领域服务：登记时核对签约方与金额，签署前确认条款全部复核完毕。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class ContractService(BaseModuleService):
    MODULE = "contract"
    ENTITY = "合同"
    OPERATION_TERM = "提交审阅"
    ACTOR_FIELD = "经办人"
    LIST_FIELDS = ["合同编号", "合同名称", "签约方", "合同金额", "签署日期", "经办人", "备注"]
    REQUIRED_FIELDS = ["合同编号", "合同名称", "签约方"]
    STATUS_ORDER = ["草稿", "审阅中", "已签署", "已归档"]
    ACTION_RULES = {"提交审阅": "审阅中", "确认签署": "已签署", "归档合同": "已归档"}
    ACTION_FROM = {
        "提交审阅": ("草稿",),
        "确认签署": ("审阅中",),
        "归档合同": ("已签署",),
    }
    TERMINAL_STATUSES = ("已归档",)
    NEGATIVE_ACTIONS = []

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "合同编号")
        if not domain.serial_ok(number, self.MODULE):
            return "合同编号须为 CONT-年份-四位流水"
        if store.find_by(self.MODULE, "合同编号", number):
            return "合同编号已经登记过，不能重复登记"
        amount = domain.parse_amount(values.get("合同金额"))
        if amount is None or amount < 0:
            return "合同金额必须是不小于 0 的数字"
        signed = domain.text_of(values, "签署日期")
        if signed and not domain.parse_date(signed):
            return "签署日期须为 YYYY-MM-DD"
        party = store.find_by("party", "单位名称", domain.text_of(values, "签约方"))
        if party is None:
            return "签约方未在签约方名册中登记"
        if party.get("status") == "已拉黑":
            return "签约方已被拉黑，不能登记新合同"
        return ""

    def after_create(self, entry: dict[str, Any]) -> None:
        party = store.find_by("party", "单位名称", entry.get("签约方"))
        if party and party.get("status") == "受限":
            entry["需加审"] = True
            entry["abnormal"] = True
        self.write_receipt(
            entry=entry, action="登记", conclusion="合同已登记，等待提交审阅"
        )

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        number = entry.get("合同编号")
        party = store.find_by("party", "单位名称", entry.get("签约方"))
        if action == "提交审阅":
            if party is None:
                return "签约方记录已不存在，无法提交审阅"
            if party.get("status") == "已拉黑":
                return "签约方已被拉黑，合同不能进入审阅"
            if party.get("status") == "受限":
                issued = [
                    row
                    for row in store.find_all("opinion", "合同编号", number)
                    if row.get("status") in ("已出具", "已采纳")
                ]
                if not issued:
                    return "签约方为受限状态，需要先出具法务意见才能提交审阅"
            return ""
        if action == "确认签署":
            clauses = store.find_all("clause", "合同编号", number)
            open_clauses = [
                row for row in clauses if row.get("status") not in ("已复核", "已作废")
            ]
            if open_clauses:
                return f"仍有 {len(open_clauses)} 条条款未完成复核，不能确认签署"
            numbers = {row.get("条款编号") for row in clauses}
            blocking = [
                row
                for row in store.rows("risk")
                if row.get("条款编号") in numbers
                and row.get("status") == "待确认"
                and row.get("风险等级") == "高"
            ]
            if blocking:
                return f"仍有 {len(blocking)} 条高风险标注未确认，不能确认签署"
            return ""
        if action == "归档合同":
            archived = [
                row
                for row in store.find_all("archive", "合同编号", number)
                if row.get("status") == "已归档"
            ]
            if not archived:
                return "合同还没有已归档的归档单，不能把合同置为已归档"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        conclusion = {
            "提交审阅": "合同进入审阅，条款开始抽取",
            "确认签署": "条款全部复核完成，合同确认签署",
            "归档合同": "合同已归档",
        }[action]
        self.write_receipt(entry=entry, action=action, conclusion=conclusion)
