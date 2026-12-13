"""审阅日志领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AuditlogService(BaseModuleService):
    MODULE = "auditlog"
    ENTITY = "审阅日志"
    OPERATION_TERM = "完成审计"
    ACTION_HOLD = None
    LIST_FIELDS = ["日志编号", "合同编号", "审阅动作", "操作人", "操作时间", "审阅结论", "备注"]
    REQUIRED_FIELDS = ["日志编号", "合同编号", "审阅动作"]
    STATUS_ORDER = ["待审计", "已审计", "已标记", "已归档"]
    ACTION_RULES = {"完成审计": "已审计", "标记问题": "已标记", "归档日志": "已归档"}
    NEGATIVE_ACTIONS = []
