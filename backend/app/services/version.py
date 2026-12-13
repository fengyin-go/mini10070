"""版本比对领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class VersionService(BaseModuleService):
    MODULE = "version"
    ENTITY = "版本"
    OPERATION_TERM = "执行比对"
    ACTION_HOLD = None
    LIST_FIELDS = ["版本编号", "合同编号", "版本号", "变更条款", "提交人", "比对结论", "备注"]
    REQUIRED_FIELDS = ["版本编号", "合同编号", "版本号"]
    STATUS_ORDER = ["待比对", "已比对", "有差异", "已确认"]
    ACTION_RULES = {"执行比对": "已比对", "标记差异": "有差异", "确认版本": "已确认"}
    NEGATIVE_ACTIONS = []
