"""履行期限领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TermService(BaseModuleService):
    MODULE = "term"
    ENTITY = "履行期限"
    OPERATION_TERM = "开始履行"
    ACTION_HOLD = None
    LIST_FIELDS = ["期限编号", "合同编号", "履行事项", "开始日期", "到期日期", "责任人", "备注"]
    REQUIRED_FIELDS = ["期限编号", "合同编号", "履行事项"]
    STATUS_ORDER = ["未开始", "履行中", "临期", "已到期"]
    ACTION_RULES = {"开始履行": "履行中", "标记临期": "临期", "标记到期": "已到期"}
    NEGATIVE_ACTIONS = []
