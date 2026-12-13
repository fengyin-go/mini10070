"""法务复核领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ReviewService(BaseModuleService):
    MODULE = "review"
    ENTITY = "复核单"
    OPERATION_TERM = "提交复核"
    ACTION_HOLD = None
    LIST_FIELDS = ["复核单号", "条款编号", "复核人", "复核结论", "复核理由", "复核时间", "备注"]
    REQUIRED_FIELDS = ["复核单号", "条款编号", "复核人"]
    STATUS_ORDER = ["待复核", "已复核", "已改判", "已退回"]
    ACTION_RULES = {"提交复核": "已复核", "登记改判": "已改判", "退回复核": "已退回"}
    NEGATIVE_ACTIONS = []
