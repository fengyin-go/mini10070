"""标注样本领域服务：入集前做去重，剔除后样本不再参与下一次抽取。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class LabelsampleService(BaseModuleService):
    MODULE = "labelsample"
    ENTITY = "标注样本"
    OPERATION_TERM = "提交标注"
    ACTOR_FIELD = "标注人"
    CONTRACT_FIELD = ""
    LIST_FIELDS = ["样本编号", "条款类型", "样本原文", "标注结论", "标注人", "标注时间", "备注"]
    REQUIRED_FIELDS = ["样本编号", "条款类型", "样本原文"]
    STATUS_ORDER = ["待标注", "已标注", "已入集", "已剔除"]
    ACTION_RULES = {"提交标注": "已标注", "纳入训练": "已入集", "剔除样本": "已剔除"}
    ACTION_FROM = {
        "提交标注": ("待标注",),
        "纳入训练": ("已标注",),
        "剔除样本": ("已标注", "已入集"),
    }
    TERMINAL_STATUSES = ("已剔除",)
    NEGATIVE_ACTIONS = ["剔除样本"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "样本编号")
        if not domain.serial_ok(number, self.MODULE):
            return "样本编号须为 LABE-年份-四位流水"
        if store.find_by(self.MODULE, "样本编号", number):
            return "样本编号已经存在，不能重复登记"
        if domain.text_of(values, "条款类型") not in domain.CLAUSE_TYPES:
            return "条款类型必须是约定的六类条款之一"
        if len(domain.text_of(values, "样本原文")) < 8:
            return "样本原文至少要 8 个字，才能进入检索语料"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        if action == "提交标注":
            conclusion = domain.text_of(values, "标注结论") or str(entry.get("标注结论") or "")
            if not conclusion:
                return "提交标注需要填写标注结论"
            return ""
        if action == "纳入训练":
            conclusion = str(entry.get("标注结论") or "").strip()
            if not conclusion:
                return "样本还没有标注结论，不能纳入训练"
            duplicated = [
                row
                for row in store.rows(self.MODULE)
                if row.get("status") == "已入集"
                and row.get("样本原文") == entry.get("样本原文")
                and row.get("标注结论") == conclusion
                and row.get("id") != entry.get("id")
            ]
            if duplicated:
                return "同样的原文与结论已经在训练集里，重复样本会让该结论被过度加权"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "提交标注":
            entry["标注结论"] = domain.text_of(values, "标注结论") or entry.get("标注结论")
            entry["标注时间"] = domain.today()
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "提交标注": f"样本结论 {entry.get('标注结论')} 已登记",
                "纳入训练": "样本已纳入训练语料，参与下一次抽取",
                "剔除样本": "样本已剔除，不再参与检索",
            }[action],
            key_parts=(entry.get("样本编号"), entry.get("标注结论", "")),
        )
