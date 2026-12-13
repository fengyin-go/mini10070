"""合同归档领域服务：归档前合同必须签署且履行期限全部到期，调阅要留下登记。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class ArchiveService(BaseModuleService):
    MODULE = "archive"
    ENTITY = "归档单"
    OPERATION_TERM = "执行归档"
    ACTOR_FIELD = "归档人"
    LIST_FIELDS = ["归档单号", "合同编号", "归档内容", "归档位置", "归档人", "归档时间", "备注"]
    REQUIRED_FIELDS = ["归档单号", "合同编号", "归档内容", "归档位置"]
    STATUS_ORDER = ["待归档", "已归档", "已调阅", "已退回"]
    ACTION_RULES = {"执行归档": "已归档", "登记调阅": "已调阅", "退回归档": "已退回"}
    ACTION_FROM = {
        "执行归档": ("待归档", "已退回"),
        "登记调阅": ("已归档",),
        "退回归档": ("已归档", "已调阅"),
    }
    TERMINAL_STATUSES = ("已退回",)
    NEGATIVE_ACTIONS = ["退回归档"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "归档单号")
        if not domain.serial_ok(number, self.MODULE):
            return "归档单号须为 ARCH-年份-四位流水"
        if store.find_by(self.MODULE, "归档单号", number):
            return "归档单号已经存在，不能重复登记"
        if store.find_by("contract", "合同编号", domain.text_of(values, "合同编号")) is None:
            return "合同编号未在合同登记中出现"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        contract = self.contract_of(entry)
        if contract is None:
            return "归档单所属合同已不存在"
        if action == "执行归档":
            if contract.get("status") != "已签署":
                return f"合同当前为「{contract.get('status')}」，签署之后才能归档"
            running = [
                row
                for row in store.find_all("term", "合同编号", entry.get("合同编号"))
                if row.get("status") != "已到期"
            ]
            if running:
                return f"还有 {len(running)} 项履行期限没有到期，合同不能归档"
            open_disputes = [
                row
                for row in store.find_all("dispute", "合同编号", entry.get("合同编号"))
                if row.get("status") in ("待处理", "处理中")
            ]
            if open_disputes:
                return f"还有 {len(open_disputes)} 起争议没有处理完，合同不能归档"
            return ""
        if action == "登记调阅" and not domain.text_of(values, "调阅人"):
            return "登记调阅需要填写调阅人"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "执行归档":
            entry["归档时间"] = domain.today()
        if action == "登记调阅":
            entry["调阅人"] = domain.text_of(values, "调阅人")
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "执行归档": f"合同已归档到 {entry.get('归档位置')}",
                "登记调阅": f"归档单由 {entry.get('调阅人')} 调阅",
                "退回归档": "归档单已退回",
            }[action],
            key_parts=(entry.get("归档单号"), entry.get("调阅人", "")),
        )
