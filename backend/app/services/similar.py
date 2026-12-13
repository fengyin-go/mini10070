"""相似条款领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SimilarService(BaseModuleService):
    MODULE = "similar"
    ENTITY = "相似条款"
    OPERATION_TERM = "确认相似"
    ACTION_HOLD = None
    LIST_FIELDS = ["相似编号", "条款编号", "对比条款", "相似度", "差异摘要", "引用状态", "备注"]
    REQUIRED_FIELDS = ["相似编号", "条款编号", "对比条款"]
    STATUS_ORDER = ["待确认", "已确认", "已引用", "已忽略"]
    ACTION_RULES = {"确认相似": "已确认", "引用条款": "已引用", "忽略相似": "已忽略"}
    NEGATIVE_ACTIONS = ["忽略相似"]
