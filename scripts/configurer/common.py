"""Small, dependency-free helpers shared by the unprivileged and root CLIs."""
import json
import re

MAX_DOCUMENT_BYTES = 64 * 1024
_GRAIN_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")


def _no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _reject_constant(name):
    raise ValueError(f"invalid JSON constant {name}")


def loads_json(data):
    """Decode strict JSON, rejecting duplicate keys and NaN/Infinity."""
    if isinstance(data, bytes):
        if len(data) > MAX_DOCUMENT_BYTES:
            raise ValueError(f"document exceeds {MAX_DOCUMENT_BYTES} bytes")
        data = data.decode("utf-8")
    elif len(data.encode("utf-8")) > MAX_DOCUMENT_BYTES:
        raise ValueError(f"document exceeds {MAX_DOCUMENT_BYTES} bytes")
    return json.loads(data, object_pairs_hook=_no_duplicate_keys,
                      parse_constant=_reject_constant)


def validate_grains_document(document):
    """Validate the narrow data contract accepted by the privileged installer."""
    if not isinstance(document, dict) or set(document) != {"grains"}:
        raise ValueError("top level must be an object containing only 'grains'")
    grains = document["grains"]
    if not isinstance(grains, dict):
        raise ValueError("'grains' must be an object")
    for name, value in grains.items():
        if not isinstance(name, str) or not _GRAIN_NAME.fullmatch(name):
            raise ValueError(f"invalid grain name: {name!r}")
        if isinstance(value, bool):
            continue
        if isinstance(value, str):
            if not value:
                raise ValueError(f"{name}: string values must not be empty")
            continue
        if isinstance(value, list):
            if any(not isinstance(item, str) or not item for item in value):
                raise ValueError(f"{name}: lists must contain non-empty strings only")
            if len(set(value)) != len(value):
                raise ValueError(f"{name}: list contains duplicates")
            continue
        raise ValueError(f"{name}: unsupported grain value type")
    return grains
