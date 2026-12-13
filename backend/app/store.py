"""持久化台账：一次写事务内可以读写多个模块，退出时统一落盘。

模块记录以 JSON 整表存放，写事务用 ``BEGIN IMMEDIATE`` 拿独占锁，事务内读到的
每个模块都会进入本次缓存，提交时只回写缓存里被触碰过的模块。这样跨模块动作
（例如「提交标注」同时写风险标注、相似条款和复核单）要么一起生效，要么一起回滚。
"""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS


class Store:
    def __init__(self):
        self.path = Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.active: ContextVar = ContextVar("workbench_transaction", default=None)
        with closing(self.connect()) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [
                    (name, json.dumps(rows, ensure_ascii=False))
                    for name, rows in SEED_ROWS.items()
                ],
            )
            db.commit()

    def connect(self):
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    @contextmanager
    def transact(self):
        """跨模块写事务：嵌套调用时复用外层事务，只在最外层提交。"""
        if self.active.get() is not None:
            yield
            return
        db = self.connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            cache: dict[str, list[dict]] = {}
            token = self.active.set((db, cache))
            try:
                yield
                for name, records in cache.items():
                    db.execute(
                        "UPDATE modules SET records=? WHERE name=?",
                        (json.dumps(records, ensure_ascii=False), name),
                    )
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
            finally:
                self.active.reset(token)
        finally:
            db.close()

    @contextmanager
    def edit(self, module):
        """单模块写事务，保留给只需要改本模块的调用方。"""
        with self.transact():
            self.rows(module)
            yield

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        return sorted(SEED_ROWS)

    def rows(self, module):
        active = self.active.get()
        if active:
            db, cache = active
            if module not in cache:
                cache[module] = self.read(db, module)
            return cache[module]
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def find_by(self, module, field, value):
        """按业务字段取值定位记录，例如按合同编号找合同。"""
        return next(
            (row for row in self.rows(module) if str(row.get(field, "")) == str(value)),
            None,
        )

    def find_all(self, module, field, value):
        return [
            row for row in self.rows(module) if str(row.get(field, "")) == str(value)
        ]

    def next_id(self, module):
        return max((int(row.get("id", 0)) for row in self.rows(module)), default=0) + 1

    def append(self, module, entry):
        """把已经构造好的记录追加进模块；必须在写事务里调用。"""
        if self.active.get() is None:
            raise RuntimeError("追加记录必须发生在写事务内")
        entry["id"] = self.next_id(module)
        self.rows(module).append(entry)
        return entry

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
