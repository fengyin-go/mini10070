"""合同登记领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ContractService(BaseModuleService):
    MODULE = "contract"
    ENTITY = "合同"
    OPERATION_TERM = "提交审阅"
    ACTION_HOLD = None
    LIST_FIELDS = ["合同编号", "合同名称", "签约方", "合同金额", "签署日期", "经办人", "备注"]
    REQUIRED_FIELDS = ["合同编号", "合同名称", "签约方"]
    STATUS_ORDER = ["草稿", "审阅中", "已签署", "已归档"]
    ACTION_RULES = {"提交审阅": "审阅中", "确认签署": "已签署", "归档合同": "已归档"}
    NEGATIVE_ACTIONS = []
