"""签约方领域服务：拉黑会把该方名下在办合同打回草稿，并留下可回查的日志。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class PartyService(BaseModuleService):
    MODULE = "party"
    ENTITY = "签约方"
    OPERATION_TERM = "核验签约方"
    ACTOR_FIELD = "维护人"
    CONTRACT_FIELD = ""
    LIST_FIELDS = ["签约方编号", "单位名称", "统一代码", "联系人", "合作等级", "维护人", "备注"]
    REQUIRED_FIELDS = ["签约方编号", "单位名称", "统一代码"]
    STATUS_ORDER = ["待核验", "已核验", "受限", "已拉黑"]
    ACTION_RULES = {"核验签约方": "已核验", "标记受限": "受限", "拉黑签约方": "已拉黑"}
    ACTION_FROM = {
        "核验签约方": ("待核验",),
        "标记受限": ("已核验",),
        "拉黑签约方": ("已核验", "受限"),
    }
    TERMINAL_STATUSES = ("已拉黑",)
    NEGATIVE_ACTIONS = ["拉黑签约方"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "签约方编号")
        if not domain.serial_ok(number, self.MODULE):
            return "签约方编号须为 PART-年份-四位流水"
        if store.find_by(self.MODULE, "签约方编号", number):
            return "签约方编号已经存在，不能重复登记"
        if store.find_by(self.MODULE, "单位名称", domain.text_of(values, "单位名称")):
            return "同名单位已经登记过，统一代码不能对应两个签约方"
        if not domain.unified_code_ok(domain.text_of(values, "统一代码")):
            return "统一代码必须是 18 位统一社会信用代码"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        if action == "核验签约方":
            if not domain.unified_code_ok(str(entry.get("统一代码") or "")):
                return "统一代码格式不合法，不能核验通过"
            return ""
        if action == "拉黑签约方":
            if not domain.text_of(values, "拉黑原因"):
                return "拉黑需要填写拉黑原因"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "拉黑签约方":
            entry["拉黑原因"] = domain.text_of(values, "拉黑原因")
            from app.services.auditlog import append_receipt

            for contract in store.rows("contract"):
                if contract.get("签约方") != entry.get("单位名称"):
                    continue
                if contract.get("status") not in ("草稿", "审阅中"):
                    continue
                contract["status"] = "草稿"
                contract["pending"] = True
                contract["abnormal"] = True
                append_receipt(
                    contract_no=str(contract.get("合同编号") or ""),
                    action="签约方拉黑回退",
                    actor=str(entry.get("维护人") or "系统"),
                    conclusion=f"签约方被拉黑，合同打回草稿：{entry.get('拉黑原因')}",
                    remark=f"party#{entry.get('id')}",
                    key=domain.receipt_key(
                        "party-blacklist", contract.get("合同编号"), entry.get("签约方编号")
                    ),
                )
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "核验签约方": "签约方资质核验通过",
                "标记受限": "签约方被标记为受限，关联合同需要加审",
                "拉黑签约方": f"签约方被拉黑：{entry.get('拉黑原因')}",
            }[action],
            key_parts=(entry.get("签约方编号"), entry.get("拉黑原因", "")),
        )
