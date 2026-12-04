"""Strict input and stable hash preimages for SnakeMath v1 records."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, NoReturn


def reject_number(value: str) -> NoReturn:
    raise ValueError(f"expected an integer, got {value}")


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for name, item in pairs:
        if name in value:
            raise ValueError(f"duplicate key: {name}")
        value[name] = item
    return value


def _validate_wire(value: object) -> None:
    if isinstance(value, str):
        value.encode("utf-8", "strict")
    elif isinstance(value, dict):
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("JSON object keys must be strings")
            key.encode("utf-8", "strict")
            _validate_wire(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _validate_wire(item)
    elif value is not None and type(value) not in (bool, int):
        raise ValueError(
            "expected only strings, integers, booleans, null or JSON containers"
        )


def decode(raw: bytes) -> Any:
    value = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=unique,
        parse_float=reject_number,
        parse_constant=reject_number,
    )
    _validate_wire(value)
    return value


def encode(value: object) -> bytes:
    """UTF-8 JSON with sorted keys, ASCII escapes, compact separators and a final LF."""
    _validate_wire(value)
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return (data + "\n").encode("ascii")


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("expected a lowercase SHA-256 digest")
    return value


def token(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(
            "expected a nonempty identifier without surrounding whitespace"
        )
    value.encode("utf-8", "strict")
    return value


def natural(value: object, *, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"expected an integer at least {minimum}")
    return value


def record(value: object, *names: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError(f"expected exactly these fields: {', '.join(names)}")
    return value


def array(value: object) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError("expected an array")
    return value
