"""争议条款领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class DisputeService(BaseModuleService):
    MODULE = "dispute"
    ENTITY = "争议条款"
    OPERATION_TERM = "接手处理"
    ACTION_HOLD = None
    LIST_FIELDS = ["争议编号", "合同编号", "争议类型", "争议金额", "提出方", "处理结论", "备注"]
    REQUIRED_FIELDS = ["争议编号", "合同编号", "争议类型"]
    STATUS_ORDER = ["待处理", "处理中", "已和解", "已诉讼"]
    ACTION_RULES = {"接手处理": "处理中", "登记和解": "已和解", "转入诉讼": "已诉讼"}
    NEGATIVE_ACTIONS = []
