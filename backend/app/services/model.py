"""模型版本领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ModelService(BaseModuleService):
    MODULE = "model"
    ENTITY = "模型版本"
    OPERATION_TERM = "提交评估"
    ACTION_HOLD = None
    LIST_FIELDS = ["版本编号", "模型名称", "样本数量", "训练时间", "准确率", "发布人", "备注"]
    REQUIRED_FIELDS = ["版本编号", "模型名称", "样本数量"]
    STATUS_ORDER = ["训练中", "待评估", "已发布", "已下线"]
    ACTION_RULES = {"提交评估": "待评估", "发布版本": "已发布", "下线版本": "已下线"}
    NEGATIVE_ACTIONS = ["下线版本"]
