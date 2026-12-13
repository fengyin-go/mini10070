"""变更记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ChangerecService(BaseModuleService):
    MODULE = "changerec"
    ENTITY = "变更记录"
    OPERATION_TERM = "批准变更"
    ACTION_HOLD = None
    LIST_FIELDS = ["变更编号", "合同编号", "变更条款", "变更原因", "提出方", "审批结论", "备注"]
    REQUIRED_FIELDS = ["变更编号", "合同编号", "变更条款"]
    STATUS_ORDER = ["待审批", "已批准", "已驳回", "已生效"]
    ACTION_RULES = {"批准变更": "已批准", "驳回变更": "已驳回", "确认生效": "已生效"}
    NEGATIVE_ACTIONS = ["驳回变更"]
