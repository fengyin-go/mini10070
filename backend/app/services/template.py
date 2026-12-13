"""条款模板领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TemplateService(BaseModuleService):
    MODULE = "template"
    ENTITY = "条款模板"
    OPERATION_TERM = "启用模板"
    ACTION_HOLD = None
    LIST_FIELDS = ["模板编号", "模板名称", "条款类型", "标准表述", "维护人", "启用状态", "备注"]
    REQUIRED_FIELDS = ["模板编号", "模板名称", "条款类型"]
    STATUS_ORDER = ["待启用", "已启用", "已停用", "已替代"]
    ACTION_RULES = {"启用模板": "已启用", "停用模板": "已停用", "替代模板": "已替代"}
    NEGATIVE_ACTIONS = ["停用模板"]
