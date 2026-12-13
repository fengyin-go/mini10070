"""签署提醒领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SignremindService(BaseModuleService):
    MODULE = "signremind"
    ENTITY = "签署提醒"
    OPERATION_TERM = "发送提醒"
    ACTION_HOLD = None
    LIST_FIELDS = ["提醒编号", "合同编号", "提醒对象", "提醒时间", "提醒方式", "响应结论", "备注"]
    REQUIRED_FIELDS = ["提醒编号", "合同编号", "提醒对象"]
    STATUS_ORDER = ["待发送", "已发送", "已响应", "已忽略"]
    ACTION_RULES = {"发送提醒": "已发送", "登记响应": "已响应", "忽略提醒": "已忽略"}
    NEGATIVE_ACTIONS = ["忽略提醒"]
