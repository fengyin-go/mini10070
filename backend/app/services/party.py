"""签约方领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PartyService(BaseModuleService):
    MODULE = "party"
    ENTITY = "签约方"
    OPERATION_TERM = "核验签约方"
    ACTION_HOLD = None
    LIST_FIELDS = ["签约方编号", "单位名称", "统一代码", "联系人", "合作等级", "维护人", "备注"]
    REQUIRED_FIELDS = ["签约方编号", "单位名称", "统一代码"]
    STATUS_ORDER = ["待核验", "已核验", "受限", "已拉黑"]
    ACTION_RULES = {"核验签约方": "已核验", "标记受限": "受限", "拉黑签约方": "已拉黑"}
    NEGATIVE_ACTIONS = []
