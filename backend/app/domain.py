"""领域基础件：编号格式、日期、金额、统一代码与幂等键。

各模块服务只在这里声明自己关心的格式与取值范围，真正的业务判断留在各自的
服务文件里，避免把合同条款审阅的规则散成一个通用配置表。
"""

from __future__ import annotations

from datetime import date, datetime
import hashlib
import re

# 业务编号格式：前缀 + 四位年份 + 四位流水。
SERIAL_PATTERN = re.compile(r"^(?P<prefix>[A-Z]{4})-(?P<year>\d{4})-(?P<serial>\d{4})$")
# 统一社会信用代码：18 位大写字母与数字。
UNIFIED_CODE_PATTERN = re.compile(r"^[0-9A-HJ-NPQRTUWXY]{18}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

PREFIX_BY_MODULE = {
    "contract": "CONT",
    "clause": "CLAU",
    "template": "TEMP",
    "risk": "RISK",
    "similar": "SIMI",
    "review": "REVI",
    "opinion": "OPIN",
    "version": "VERS",
    "model": "MODE",
    "labelsample": "LABE",
    "rule": "RULE",
    "signremind": "SIGN",
    "party": "PART",
    "term": "TERM",
    "obligation": "OBLI",
    "changerec": "CHAN",
    "dispute": "DISP",
    "archive": "ARCH",
    "auditlog": "AUDI",
    "metric": "METR",
}

CLAUSE_TYPES = ("违约责任", "保密义务", "知识产权", "付款条件", "争议解决", "解除终止")
RISK_LEVELS = ("高", "中", "低")


def text_of(values, field) -> str:
    """把请求里的字段统一成去首尾空白的字符串。"""
    return str(values.get(field) or "").strip()


def serial_ok(value: str, module: str) -> bool:
    match = SERIAL_PATTERN.match(value)
    return bool(match and match.group("prefix") == PREFIX_BY_MODULE.get(module))


def parse_date(value: str) -> date | None:
    if not DATE_PATTERN.match(value):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_amount(value) -> float | None:
    try:
        amount = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    if amount != amount or amount in (float("inf"), float("-inf")):
        return None
    return amount


def unified_code_ok(value: str) -> bool:
    return bool(UNIFIED_CODE_PATTERN.match(value))


def percent(value) -> float | None:
    """把「0.82」或「82%」都解析成 0~1 的比例。"""
    raw = str(value or "").strip()
    if not raw:
        return None
    scaled = raw.endswith("%")
    number = parse_amount(raw[:-1] if scaled else raw)
    if number is None:
        return None
    ratio = number / 100 if scaled else number
    if ratio < 0 or ratio > 1:
        return None
    return ratio


def today() -> str:
    return date.today().isoformat()


def receipt_key(*parts) -> str:
    """幂等键：同一业务对象上的同一动作重复送达时得到同一个键。"""
    joined = "|".join(str(part or "").strip() for part in parts)
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:16]


def new_serial(module: str, rows) -> str:
    """按模块前缀和当前年份生成下一个可用编号。"""
    prefix = PREFIX_BY_MODULE.get(module, "MODU")
    year = date.today().year
    used = set()
    for row in rows:
        for value in row.values():
            match = SERIAL_PATTERN.match(str(value))
            if match and match.group("prefix") == prefix:
                used.add(int(match.group("serial")))
    serial = 1
    while serial in used:
        serial += 1
    return f"{prefix}-{year}-{serial:04d}"
