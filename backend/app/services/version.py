"""版本比对领域服务：版本号必须递增，确认版本前差异条款的风险要全部处理完。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


def latest_version_number(contract_no: str) -> int:
    numbers = []
    for row in store.find_all("version", "合同编号", contract_no):
        value = domain.parse_amount(row.get("版本号"))
        if value is not None:
            numbers.append(int(value))
    return max(numbers, default=0)


def latest_version_number_before(entry: dict[str, Any]) -> int:
    current = domain.parse_amount(entry.get("版本号")) or 0
    numbers = []
    for row in store.find_all("version", "合同编号", entry.get("合同编号")):
        value = domain.parse_amount(row.get("版本号"))
        if value is not None and int(value) < int(current):
            numbers.append(int(value))
    return max(numbers, default=0)


class VersionService(BaseModuleService):
    MODULE = "version"
    ENTITY = "版本"
    OPERATION_TERM = "执行比对"
    ACTOR_FIELD = "提交人"
    LIST_FIELDS = ["版本编号", "合同编号", "版本号", "变更条款", "提交人", "比对结论", "备注"]
    REQUIRED_FIELDS = ["版本编号", "合同编号", "版本号", "变更条款"]
    STATUS_ORDER = ["待比对", "已比对", "有差异", "已确认"]
    ACTION_RULES = {"执行比对": "已比对", "标记差异": "有差异", "确认版本": "已确认"}
    ACTION_FROM = {
        "执行比对": ("待比对",),
        "标记差异": ("已比对",),
        "确认版本": ("已比对", "有差异"),
    }
    TERMINAL_STATUSES = ("已确认",)
    NEGATIVE_ACTIONS = ["标记差异"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "版本编号")
        if not domain.serial_ok(number, self.MODULE):
            return "版本编号须为 VERS-年份-四位流水"
        if store.find_by(self.MODULE, "版本编号", number):
            return "版本编号已经存在，不能重复登记"
        contract_no = domain.text_of(values, "合同编号")
        if store.find_by("contract", "合同编号", contract_no) is None:
            return "合同编号未在合同登记中出现"
        version = domain.parse_amount(values.get("版本号"))
        if version is None or int(version) <= 0:
            return "版本号必须是不小于 1 的整数"
        if int(version) <= latest_version_number(contract_no):
            return "版本号必须大于该合同已有的最大版本号"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        contract = self.contract_of(entry)
        if contract is None:
            return "版本所属合同已不存在"
        if action == "标记差异" and not domain.text_of(values, "比对结论"):
            return "标记差异需要填写比对结论"
        if action == "确认版本":
            changed = [
                part.strip()
                for part in str(entry.get("变更条款") or "").split("、")
                if part.strip()
            ]
            open_marks = [
                row
                for row in store.rows("risk")
                if row.get("条款编号") in changed and row.get("status") == "待确认"
            ]
            if open_marks:
                return f"变更条款里还有 {len(open_marks)} 条风险标注未确认，版本不能确认"
            if contract.get("status") == "已归档":
                return "合同已归档，不能再确认新版本"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "执行比对":
            previous = latest_version_number_before(entry)
            changed = [part for part in str(entry.get("变更条款") or "").split("、") if part.strip()]
            entry["比对结论"] = (
                f"与版本 {previous} 相比变更 {len(changed)} 条条款"
                if previous
                else "首个版本，无历史可比"
            )
        if action == "标记差异":
            entry["比对结论"] = domain.text_of(values, "比对结论")
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "执行比对": entry.get("比对结论") or "版本已比对",
                "标记差异": f"版本存在差异：{entry.get('比对结论')}",
                "确认版本": "版本差异已逐条确认",
            }[action],
            key_parts=(entry.get("版本编号"), entry.get("版本号")),
        )
