"""模块服务基类：共享查询、登记、动作和统计骨架，业务差异留在各模块文件。

基类只负责三件事：把登记请求收敛成一条记录、把动作请求收敛成一次状态迁移、
把每次生效的动作写成可回查的审阅回执。字段校验、状态前置条件、跨模块写入
都由各模块自己的 ``validate_new`` / ``before_action`` / ``after_action`` 决定。
"""

from __future__ import annotations

from typing import Any

from app import domain
from app.store import store


class BaseModuleService:
    MODULE = ""
    ENTITY = ""
    LIST_FIELDS: list[str] = []
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER: list[str] = []
    ACTION_RULES: dict[str, str] = {}
    ACTION_FROM: dict[str, tuple[str, ...]] = {}
    NEGATIVE_ACTIONS: list[str] = []
    TERMINAL_STATUSES: tuple[str, ...] = ()
    ACTOR_FIELD = "经办人"
    CONTRACT_FIELD = "合同编号"

    # ---------- 查询 ----------

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row
                    for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [
                row for row in rows if keyword.casefold() in str(row.get(field, "")).casefold()
            ]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start : start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    # ---------- 登记 ----------

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        with store.transact():
            return self._create_entry(values)

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        missing = [
            field
            for field in self.REQUIRED_FIELDS
            if not domain.text_of(values, field)
        ]
        if missing:
            return None, f"缺少必填字段：{'、'.join(missing)}"
        problem = self.validate_new(values)
        if problem:
            return None, problem
        rows = store.rows(self.MODULE)
        entry = {"id": domain_int_id(rows)}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        self.after_create(entry)
        return entry, ""

    def validate_new(self, values: dict[str, Any]) -> str:
        """登记前的业务校验；返回空串表示通过。"""
        return ""

    def after_create(self, entry: dict[str, Any]) -> None:
        """登记成功后触发的跨模块写入。"""
        return None

    # ---------- 动作 ----------

    def run_action(
        self, entry_id: int, action: str, values: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        with store.transact():
            return self._run_action(entry_id, action, values or {})

    def _run_action(
        self, entry_id: int, action: str, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.ENTITY}可执行范围"
        key = self.receipt_key_for(entry, action)
        if entry.get("status") == target and self.already_handled(key):
            return entry, f"{self.ENTITY}已{action}，重复请求未重复生效"
        allowed = self.ACTION_FROM.get(action)
        if allowed and entry.get("status") not in allowed:
            return None, f"{self.ENTITY}当前为「{entry.get('status')}」，不能执行「{action}」"
        problem = self.before_action(entry, action, values)
        if problem:
            return None, problem
        entry["status"] = target
        entry["pending"] = target not in self.TERMINAL_STATUSES
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        self.after_action(entry, action, values)
        return entry, f"{self.ENTITY}已{action}"

    def before_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> str:
        """动作前置条件；返回空串表示可以执行。"""
        return ""

    def after_action(self, entry: dict[str, Any], action: str, values: dict[str, Any]) -> None:
        """动作生效后的跨模块写入。"""
        return None

    # ---------- 跨模块辅助 ----------

    def contract_of(self, entry: dict[str, Any]) -> dict[str, Any] | None:
        number = str(entry.get(self.CONTRACT_FIELD) or "").strip()
        if not number:
            return None
        return store.find_by("contract", "合同编号", number)

    def already_handled(self, key: str) -> bool:
        """同一幂等键的请求是否已经生效过。"""
        if not key:
            return False
        return any(row.get("幂等键") == key for row in store.rows("auditlog"))

    def idempotency_parts(self, entry: dict[str, Any], action: str) -> tuple:
        """幂等键的业务组成；同一业务对象上的同一动作必须得到同一个键。"""
        return (str(entry.get(self.CONTRACT_FIELD) or entry.get("id") or ""),)

    def receipt_key_for(self, entry: dict[str, Any], action: str) -> str:
        return domain.receipt_key(
            self.MODULE, entry.get("id"), action, *self.idempotency_parts(entry, action)
        )

    def receipt_contract_no(self, entry: dict[str, Any]) -> str:
        """回执挂在哪一份合同上；条款级记录要顺着条款找到所属合同。"""
        value = str(entry.get(self.CONTRACT_FIELD) or "").strip()
        if self.CONTRACT_FIELD == "条款编号" and value:
            clause = store.find_by("clause", "条款编号", value)
            return str(clause.get("合同编号") or "") if clause else ""
        return value

    def write_receipt(
        self,
        *,
        entry: dict[str, Any],
        action: str,
        conclusion: str,
        key_parts: tuple = (),
    ) -> dict[str, Any] | None:
        from app.services.auditlog import append_receipt

        key = domain.receipt_key(
            self.MODULE, entry.get("id"), action, *key_parts or self.idempotency_parts(entry, action)
        )
        if self.already_handled(key):
            return None
        return append_receipt(
            contract_no=self.receipt_contract_no(entry),
            action=f"{self.ENTITY}{action}",
            actor=str(entry.get(self.ACTOR_FIELD) or "系统"),
            conclusion=conclusion,
            remark=f"{self.MODULE}#{entry.get('id')}",
            key=key,
        )

    def domain_snapshot(self) -> dict[str, Any]:
        """返回本模块的状态统计与业务对象，供其他模块读取。"""
        rows = store.rows(self.MODULE)
        by_status = {
            status: sum(1 for row in rows if row.get("status") == status)
            for status in self.STATUS_ORDER
        }
        return {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "artifact": f"{self.ENTITY}状态记录",
            "count": len(rows),
            "by_status": by_status,
            "abnormal": sum(1 for row in rows if row.get("abnormal")),
        }


def domain_int_id(rows) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1
