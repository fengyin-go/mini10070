"""义务清单领域服务：确认履行前不能有未处理的临期事项，违约会生成争议条款。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class ObligationService(BaseModuleService):
    MODULE = "obligation"
    ENTITY = "义务"
    OPERATION_TERM = "开始履行"
    ACTOR_FIELD = "核验人"
    LIST_FIELDS = ["义务编号", "合同编号", "义务内容", "承担方", "履行状态", "核验人", "备注"]
    REQUIRED_FIELDS = ["义务编号", "合同编号", "义务内容", "承担方"]
    STATUS_ORDER = ["待履行", "履行中", "已履行", "已违约"]
    ACTION_RULES = {"开始履行": "履行中", "确认履行": "已履行", "标记违约": "已违约"}
    ACTION_FROM = {
        "开始履行": ("待履行",),
        "确认履行": ("履行中",),
        "标记违约": ("待履行", "履行中"),
    }
    TERMINAL_STATUSES = ("已履行",)
    NEGATIVE_ACTIONS = ["标记违约"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "义务编号")
        if not domain.serial_ok(number, self.MODULE):
            return "义务编号须为 OBLI-年份-四位流水"
        if store.find_by(self.MODULE, "义务编号", number):
            return "义务编号已经存在，不能重复登记"
        if store.find_by("contract", "合同编号", domain.text_of(values, "合同编号")) is None:
            return "合同编号未在合同登记中出现"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        contract = self.contract_of(entry)
        if contract is None:
            return "义务所属合同已不存在"
        if action == "确认履行":
            near = [
                row
                for row in store.find_all("term", "合同编号", entry.get("合同编号"))
                if row.get("status") == "临期"
            ]
            if near:
                return f"同合同还有 {len(near)} 项临期事项没有处理，义务不能确认履行"
            return ""
        if action == "标记违约" and not domain.text_of(values, "违约说明"):
            return "标记违约需要填写违约说明"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "确认履行":
            entry["履行状态"] = "已履行"
        if action == "标记违约":
            entry["履行状态"] = "已违约"
            entry["违约说明"] = domain.text_of(values, "违约说明")
            amount = domain.parse_amount(values.get("争议金额")) or 0
            store.append(
                "dispute",
                {
                    "争议编号": domain.new_serial("dispute", store.rows("dispute")),
                    "合同编号": entry.get("合同编号"),
                    "争议类型": "义务违约",
                    "争议金额": amount,
                    "提出方": entry.get("承担方") or "",
                    "处理结论": "",
                    "备注": f"由义务 {entry.get('义务编号')} 违约转入：{entry.get('违约说明')}",
                    "来源义务编号": entry.get("义务编号"),
                    "status": "待处理",
                    "pending": True,
                    "abnormal": True,
                },
            )
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "开始履行": f"义务 {entry.get('义务编号')} 开始履行",
                "确认履行": "义务已确认履行",
                "标记违约": f"义务违约并生成争议：{entry.get('违约说明')}",
            }[action],
            key_parts=(entry.get("义务编号"), entry.get("违约说明", "")),
        )
