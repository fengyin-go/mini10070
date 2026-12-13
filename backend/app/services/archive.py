"""合同归档领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ArchiveService(BaseModuleService):
    MODULE = "archive"
    ENTITY = "归档单"
    OPERATION_TERM = "执行归档"
    ACTION_HOLD = None
    LIST_FIELDS = ["归档单号", "合同编号", "归档内容", "归档位置", "归档人", "归档时间", "备注"]
    REQUIRED_FIELDS = ["归档单号", "合同编号", "归档内容"]
    STATUS_ORDER = ["待归档", "已归档", "已调阅", "已退回"]
    ACTION_RULES = {"执行归档": "已归档", "登记调阅": "已调阅", "退回归档": "已退回"}
    NEGATIVE_ACTIONS = []
