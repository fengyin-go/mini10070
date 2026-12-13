"""标注样本领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class LabelsampleService(BaseModuleService):
    MODULE = "labelsample"
    ENTITY = "标注样本"
    OPERATION_TERM = "提交标注"
    ACTION_HOLD = None
    LIST_FIELDS = ["样本编号", "条款类型", "样本原文", "标注结论", "标注人", "标注时间", "备注"]
    REQUIRED_FIELDS = ["样本编号", "条款类型", "样本原文"]
    STATUS_ORDER = ["待标注", "已标注", "已入集", "已剔除"]
    ACTION_RULES = {"提交标注": "已标注", "纳入训练": "已入集", "剔除样本": "已剔除"}
    NEGATIVE_ACTIONS = []
