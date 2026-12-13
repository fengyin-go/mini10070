"""审阅指标领域服务：统计口径直接取自风险标注与复核单，改判率过高时卡住发布。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store

REVISION_ALERT = 0.3


def review_rates() -> tuple[float, float]:
    """自动通过率与改判率：分母是全部风险标注，分子分别是已确认与已改判。"""
    marks = store.rows("risk")
    if not marks:
        return 0.0, 0.0
    confirmed = sum(1 for row in marks if row.get("status") == "已确认")
    revised = sum(1 for row in marks if row.get("status") == "已改判")
    return round(confirmed / len(marks), 4), round(revised / len(marks), 4)


class MetricService(BaseModuleService):
    MODULE = "metric"
    ENTITY = "审阅指标"
    OPERATION_TERM = "完成统计"
    ACTOR_FIELD = "统计人"
    CONTRACT_FIELD = ""
    LIST_FIELDS = ["指标编号", "统计周期", "自动通过率", "改判率", "统计人", "发布状态", "备注"]
    REQUIRED_FIELDS = ["指标编号", "统计周期"]
    STATUS_ORDER = ["待统计", "已统计", "已发布", "已归档"]
    ACTION_RULES = {"完成统计": "已统计", "发布指标": "已发布", "归档指标": "已归档"}
    ACTION_FROM = {
        "完成统计": ("待统计",),
        "发布指标": ("已统计",),
        "归档指标": ("已发布",),
    }
    TERMINAL_STATUSES = ("已归档",)
    NEGATIVE_ACTIONS = []

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "指标编号")
        if not domain.serial_ok(number, self.MODULE):
            return "指标编号须为 METR-年份-四位流水"
        if store.find_by(self.MODULE, "指标编号", number):
            return "指标编号已经存在，不能重复登记"
        if store.find_by(self.MODULE, "统计周期", domain.text_of(values, "统计周期")):
            return "同一统计周期已经有一条指标，不能重复统计"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        if action == "完成统计":
            if not store.rows("risk"):
                return "还没有任何风险标注，无法统计自动通过率"
            return ""
        if action == "发布指标":
            revision = domain.percent(entry.get("改判率"))
            if revision is None:
                return "改判率还没有统计结果，不能发布"
            if revision > REVISION_ALERT:
                waiting = [
                    row
                    for row in store.rows("model")
                    if row.get("status") in ("训练中", "待评估")
                ]
                if not waiting:
                    return (
                        f"改判率 {revision} 超过 {REVISION_ALERT}，"
                        "需要先有训练中或待评估的模型版本才能发布指标"
                    )
            return ""
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "完成统计":
            passed, revised = review_rates()
            entry["自动通过率"] = passed
            entry["改判率"] = revised
            entry["统计样本数"] = len(store.rows("risk"))
            entry["发布状态"] = "已统计"
        if action == "发布指标":
            entry["发布状态"] = "已发布"
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "完成统计": f"自动通过率 {entry.get('自动通过率')}，改判率 {entry.get('改判率')}",
                "发布指标": "指标已发布，驱动模型迭代",
                "归档指标": "指标已归档",
            }[action],
            key_parts=(entry.get("指标编号"), entry.get("统计周期")),
        )
