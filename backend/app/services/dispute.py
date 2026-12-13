"""争议条款领域服务：和解结论会回写到来源义务，诉讼则冻结对应的履行确认。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class DisputeService(BaseModuleService):
    MODULE = "dispute"
    ENTITY = "争议条款"
    OPERATION_TERM = "接手处理"
    ACTOR_FIELD = "提出方"
    LIST_FIELDS = ["争议编号", "合同编号", "争议类型", "争议金额", "提出方", "处理结论", "备注"]
    REQUIRED_FIELDS = ["争议编号", "合同编号", "争议类型"]
    STATUS_ORDER = ["待处理", "处理中", "已和解", "已诉讼"]
    ACTION_RULES = {"接手处理": "处理中", "登记和解": "已和解", "转入诉讼": "已诉讼"}
    ACTION_FROM = {
        "接手处理": ("待处理",),
        "登记和解": ("处理中",),
        "转入诉讼": ("处理中",),
    }
    TERMINAL_STATUSES = ("已和解", "已诉讼")
    NEGATIVE_ACTIONS = ["转入诉讼"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "争议编号")
        if not domain.serial_ok(number, self.MODULE):
            return "争议编号须为 DISP-年份-四位流水"
        if store.find_by(self.MODULE, "争议编号", number):
            return "争议编号已经存在，不能重复登记"
        if store.find_by("contract", "合同编号", domain.text_of(values, "合同编号")) is None:
            return "合同编号未在合同登记中出现"
        amount = domain.parse_amount(values.get("争议金额"))
        if amount is None or amount < 0:
            return "争议金额必须是不小于 0 的数字"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        if action == "登记和解":
            if not domain.text_of(values, "处理结论"):
                return "登记和解需要填写处理结论"
            source = str(entry.get("来源义务编号") or "")
            if source:
                obligation = store.find_by("obligation", "义务编号", source)
                if obligation is None:
                    return "争议引用的来源义务已不存在，和解结论无处回写"
                if obligation.get("status") != "已违约":
                    return f"来源义务当前为「{obligation.get('status')}」，和解结论与义务状态不一致"
            return ""
        if action == "转入诉讼" and not domain.text_of(values, "处理结论"):
            return "转入诉讼需要填写处理结论"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action in ("登记和解", "转入诉讼"):
            entry["处理结论"] = domain.text_of(values, "处理结论")
        if action == "登记和解":
            source = str(entry.get("来源义务编号") or "")
            obligation = store.find_by("obligation", "义务编号", source) if source else None
            if obligation is not None:
                obligation["status"] = "已履行"
                obligation["pending"] = False
                obligation["abnormal"] = False
                obligation["履行状态"] = "已履行"
                obligation["备注"] = f"{obligation.get('备注')}；争议 {entry.get('争议编号')} 和解后恢复履行"
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "接手处理": "争议已接手处理",
                "登记和解": f"争议和解：{entry.get('处理结论')}，来源义务恢复履行",
                "转入诉讼": f"争议转入诉讼：{entry.get('处理结论')}",
            }[action],
            key_parts=(entry.get("争议编号"), entry.get("处理结论", "")),
        )
