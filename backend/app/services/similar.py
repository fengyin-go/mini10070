"""相似条款领域服务：引用前要求对比条款已经复核，引用结果回写到风险说明。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store


class SimilarService(BaseModuleService):
    MODULE = "similar"
    ENTITY = "相似条款"
    OPERATION_TERM = "确认相似"
    ACTOR_FIELD = "条款编号"
    CONTRACT_FIELD = "条款编号"
    LIST_FIELDS = ["相似编号", "条款编号", "对比条款", "相似度", "差异摘要", "引用状态", "备注"]
    REQUIRED_FIELDS = ["相似编号", "条款编号", "对比条款"]
    STATUS_ORDER = ["待确认", "已确认", "已引用", "已忽略"]
    ACTION_RULES = {"确认相似": "已确认", "引用条款": "已引用", "忽略相似": "已忽略"}
    ACTION_FROM = {
        "确认相似": ("待确认",),
        "引用条款": ("待确认", "已确认"),
        "忽略相似": ("待确认", "已确认"),
    }
    TERMINAL_STATUSES = ("已忽略",)
    NEGATIVE_ACTIONS = ["忽略相似"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "相似编号")
        if not domain.serial_ok(number, self.MODULE):
            return "相似编号须为 SIMI-年份-四位流水"
        if store.find_by(self.MODULE, "相似编号", number):
            return "相似编号已经存在，不能重复登记"
        source = domain.text_of(values, "条款编号")
        peer = domain.text_of(values, "对比条款")
        if store.find_by("clause", "条款编号", source) is None:
            return "条款编号未在条款抽取中出现"
        if store.find_by("clause", "条款编号", peer) is None:
            return "对比条款未在条款抽取中出现"
        if source == peer:
            return "对比条款不能是条款自身"
        score = domain.parse_amount(values.get("相似度"))
        if score is None or not 0 <= score <= 1:
            return "相似度必须是 0 到 1 之间的数值"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        peer = store.find_by("clause", "条款编号", entry.get("对比条款"))
        source = store.find_by("clause", "条款编号", entry.get("条款编号"))
        if source is None or peer is None:
            return "相似条款引用的条款已不存在，无法继续处理"
        if source.get("status") == "已作废":
            return "本条款已作废，相似关系不能再处理"
        if action == "引用条款":
            if peer.get("status") != "已复核":
                return "对比条款还没有完成复核，不能作为审阅依据被引用"
            if source.get("合同编号") == peer.get("合同编号"):
                return "同一合同内部的条款不能互相引用作为依据"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "引用条款":
            entry["引用状态"] = "已引用"
            marks = store.find_all("risk", "条款编号", entry.get("条款编号"))
            for mark in marks:
                if mark.get("status") in ("待确认", "已确认"):
                    mark["风险说明"] = (
                        f"{mark.get('风险说明')}；引用 {entry.get('对比条款')} 作为依据"
                    )
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "确认相似": "相似关系已确认",
                "引用条款": f"已引用 {entry.get('对比条款')} 作为审阅依据",
                "忽略相似": "相似关系已忽略",
            }[action],
            key_parts=(entry.get("相似编号"), entry.get("对比条款")),
        )
