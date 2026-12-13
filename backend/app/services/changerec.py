"""变更记录领域服务：生效的变更会生成一个待比对的新版本，版本号在原基础上递增。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class ChangerecService(BaseModuleService):
    MODULE = "changerec"
    ENTITY = "变更记录"
    OPERATION_TERM = "批准变更"
    ACTOR_FIELD = "提出方"
    LIST_FIELDS = ["变更编号", "合同编号", "变更条款", "变更原因", "提出方", "审批结论", "备注"]
    REQUIRED_FIELDS = ["变更编号", "合同编号", "变更条款", "变更原因"]
    STATUS_ORDER = ["待审批", "已批准", "已驳回", "已生效"]
    ACTION_RULES = {"批准变更": "已批准", "驳回变更": "已驳回", "确认生效": "已生效"}
    ACTION_FROM = {
        "批准变更": ("待审批",),
        "驳回变更": ("待审批",),
        "确认生效": ("已批准",),
    }
    TERMINAL_STATUSES = ("已驳回",)
    NEGATIVE_ACTIONS = ["驳回变更"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "变更编号")
        if not domain.serial_ok(number, self.MODULE):
            return "变更编号须为 CHAN-年份-四位流水"
        if store.find_by(self.MODULE, "变更编号", number):
            return "变更编号已经存在，不能重复登记"
        if store.find_by("contract", "合同编号", domain.text_of(values, "合同编号")) is None:
            return "合同编号未在合同登记中出现"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        contract = self.contract_of(entry)
        if contract is None:
            return "变更所属合同已不存在"
        if action == "驳回变更" and not domain.text_of(values, "审批结论"):
            return "驳回变更需要填写审批结论"
        if action == "确认生效":
            if contract.get("status") == "已归档":
                return "合同已归档，变更不能再生效"
            pending = [
                row
                for row in store.find_all("changerec", "合同编号", entry.get("合同编号"))
                if row.get("status") == "待审批"
            ]
            if pending:
                return f"同合同还有 {len(pending)} 条变更待审批，变更不能逐条生效"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action in ("批准变更", "驳回变更"):
            entry["审批结论"] = domain.text_of(values, "审批结论") or entry.get("审批结论")
        if action == "确认生效":
            from app.services.version import latest_version_number

            next_number = latest_version_number(str(entry.get("合同编号"))) + 1
            store.append(
                "version",
                {
                    "版本编号": domain.new_serial("version", store.rows("version")),
                    "合同编号": entry.get("合同编号"),
                    "版本号": next_number,
                    "变更条款": entry.get("变更条款"),
                    "提交人": entry.get("提出方") or "系统",
                    "比对结论": "",
                    "备注": f"由变更 {entry.get('变更编号')} 生效生成",
                    "status": "待比对",
                    "pending": True,
                    "abnormal": False,
                },
            )
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "批准变更": "变更已批准",
                "驳回变更": f"变更已驳回：{entry.get('审批结论')}",
                "确认生效": "变更已生效并生成待比对版本",
            }[action],
            key_parts=(entry.get("变更编号"), entry.get("审批结论", "")),
        )
