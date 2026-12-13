"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.contract import ContractService
from app.services.clause import ClauseService
from app.services.template import TemplateService
from app.services.risk import RiskService
from app.services.similar import SimilarService
from app.services.review import ReviewService
from app.services.opinion import OpinionService
from app.services.version import VersionService
from app.services.model import ModelService
from app.services.labelsample import LabelsampleService
from app.services.rule import RuleService
from app.services.signremind import SignremindService
from app.services.party import PartyService
from app.services.term import TermService
from app.services.obligation import ObligationService
from app.services.changerec import ChangerecService
from app.services.dispute import DisputeService
from app.services.archive import ArchiveService
from app.services.auditlog import AuditlogService
from app.services.metric import MetricService

SERVICES: dict[str, BaseModuleService] = {
    "contract": ContractService(),
    "clause": ClauseService(),
    "template": TemplateService(),
    "risk": RiskService(),
    "similar": SimilarService(),
    "review": ReviewService(),
    "opinion": OpinionService(),
    "version": VersionService(),
    "model": ModelService(),
    "labelsample": LabelsampleService(),
    "rule": RuleService(),
    "signremind": SignremindService(),
    "party": PartyService(),
    "term": TermService(),
    "obligation": ObligationService(),
    "changerec": ChangerecService(),
    "dispute": DisputeService(),
    "archive": ArchiveService(),
    "auditlog": AuditlogService(),
    "metric": MetricService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
