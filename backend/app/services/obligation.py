"""义务清单领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ObligationService(BaseModuleService):
    MODULE = "obligation"
    ENTITY = "义务"
    OPERATION_TERM = "开始履行"
    ACTION_HOLD = None
    LIST_FIELDS = ["义务编号", "合同编号", "义务内容", "承担方", "履行状态", "核验人", "备注"]
    REQUIRED_FIELDS = ["义务编号", "合同编号", "义务内容"]
    STATUS_ORDER = ["待履行", "履行中", "已履行", "已违约"]
    ACTION_RULES = {"开始履行": "履行中", "确认履行": "已履行", "标记违约": "已违约"}
    NEGATIVE_ACTIONS = []
