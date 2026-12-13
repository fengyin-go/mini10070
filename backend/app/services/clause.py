"""条款抽取领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ClauseService(BaseModuleService):
    MODULE = "clause"
    ENTITY = "条款"
    OPERATION_TERM = "提交标注"
    ACTION_HOLD = None
    LIST_FIELDS = ["条款编号", "合同编号", "条款类型", "条款原文", "所在位置", "抽取人", "备注"]
    REQUIRED_FIELDS = ["条款编号", "合同编号", "条款类型"]
    STATUS_ORDER = ["待标注", "已标注", "已复核", "已作废"]
    ACTION_RULES = {"提交标注": "已标注", "完成复核": "已复核", "作废条款": "已作废"}
    NEGATIVE_ACTIONS = ["作废条款"]
