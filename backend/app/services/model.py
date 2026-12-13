"""模型版本领域服务：评估时核对样本数量与准确率，发布与下线都要看抽取是否还在用。"""

from __future__ import annotations

from typing import Any

from app import domain
from app.services.base import BaseModuleService
from app.store import store

MIN_ACCURACY = 0.8


def trained_sample_count() -> int:
    return sum(1 for row in store.rows("labelsample") if row.get("status") == "已入集")


class ModelService(BaseModuleService):
    MODULE = "model"
    ENTITY = "模型版本"
    OPERATION_TERM = "提交评估"
    ACTOR_FIELD = "发布人"
    CONTRACT_FIELD = ""
    LIST_FIELDS = ["版本编号", "模型名称", "样本数量", "训练时间", "准确率", "发布人", "备注"]
    REQUIRED_FIELDS = ["版本编号", "模型名称", "样本数量", "准确率"]
    STATUS_ORDER = ["训练中", "待评估", "已发布", "已下线"]
    ACTION_RULES = {"提交评估": "待评估", "发布版本": "已发布", "下线版本": "已下线"}
    ACTION_FROM = {
        "提交评估": ("训练中",),
        "发布版本": ("待评估",),
        "下线版本": ("已发布",),
    }
    TERMINAL_STATUSES = ("已下线",)
    NEGATIVE_ACTIONS = ["下线版本"]

    def validate_new(self, values: dict[str, Any]) -> str:
        number = domain.text_of(values, "版本编号")
        if not domain.serial_ok(number, self.MODULE):
            return "模型版本编号须为 MODE-年份-四位流水"
        if store.find_by(self.MODULE, "版本编号", number):
            return "模型版本编号已经存在，不能重复登记"
        samples = domain.parse_amount(values.get("样本数量"))
        if samples is None or int(samples) < 0:
            return "样本数量必须是不小于 0 的整数"
        if domain.percent(values.get("准确率")) is None:
            return "准确率必须是 0 到 1 之间的小数或百分数"
        return ""

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        if action == "提交评估":
            declared = domain.parse_amount(entry.get("样本数量")) or 0
            available = trained_sample_count()
            if int(declared) > available:
                return f"样本数量 {int(declared)} 超过已入集样本 {available}，先把样本纳入训练"
            accuracy = domain.percent(entry.get("准确率"))
            if accuracy is None or accuracy < MIN_ACCURACY:
                return f"准确率低于 {MIN_ACCURACY}，不能提交评估"
            return ""
        if action == "发布版本":
            published = [
                row
                for row in store.rows(self.MODULE)
                if row.get("模型名称") == entry.get("模型名称")
                and row.get("status") == "已发布"
                and row.get("id") != entry.get("id")
            ]
            if published:
                return "同名模型已经有一个发布中的版本，先下线旧版本"
            return ""
        if action == "下线版本":
            waiting = [row for row in store.rows("clause") if row.get("status") == "待标注"]
            other_published = [
                row
                for row in store.rows(self.MODULE)
                if row.get("status") == "已发布" and row.get("id") != entry.get("id")
            ]
            if waiting and not other_published:
                return f"还有 {len(waiting)} 条待标注条款依赖当前模型，下线后没有可用版本"
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        if action == "提交评估":
            entry["训练时间"] = domain.today()
        self.write_receipt(
            entry=entry,
            action=action,
            conclusion={
                "提交评估": f"模型版本进入评估，样本数量 {entry.get('样本数量')}",
                "发布版本": "模型版本已发布，抽取按该版本取建议",
                "下线版本": "模型版本已下线",
            }[action],
            key_parts=(entry.get("版本编号"), entry.get("模型名称")),
        )
