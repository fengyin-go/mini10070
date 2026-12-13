"""风险标注领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class RiskService(BaseModuleService):
    MODULE = "risk"
    ENTITY = "风险标注"
    OPERATION_TERM = "确认标注"
    ACTION_HOLD = None
    LIST_FIELDS = ["标注编号", "条款编号", "风险等级", "风险说明", "标注人", "标注时间", "备注"]
    REQUIRED_FIELDS = ["标注编号", "条款编号", "风险等级"]
    STATUS_ORDER = ["待确认", "已确认", "已改判", "已忽略"]
    ACTION_RULES = {"确认标注": "已确认", "改判标注": "已改判", "忽略标注": "已忽略"}
    NEGATIVE_ACTIONS = ["忽略标注"]
