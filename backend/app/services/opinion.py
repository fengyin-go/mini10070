"""法务意见领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class OpinionService(BaseModuleService):
    MODULE = "opinion"
    ENTITY = "意见单"
    OPERATION_TERM = "出具意见"
    ACTION_HOLD = None
    LIST_FIELDS = ["意见编号", "合同编号", "意见类型", "意见内容", "出具人", "出具时间", "备注"]
    REQUIRED_FIELDS = ["意见编号", "合同编号", "意见类型"]
    STATUS_ORDER = ["草稿", "已出具", "已采纳", "已驳回"]
    ACTION_RULES = {"出具意见": "已出具", "采纳意见": "已采纳", "驳回意见": "已驳回"}
    NEGATIVE_ACTIONS = ["驳回意见"]
