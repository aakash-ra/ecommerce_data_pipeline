import json
import math

MAX_RECORD_ID = 50
MAX_REASON = 255


def clean_text(value: str) -> str:
    value = value.replace("\x00", "")
    return value.encode("utf-8", "ignore").decode("utf-8")


def clean_value(value: object) -> object:
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {clean_text(str(key)): clean_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [clean_value(item) for item in value]
    return value


def short_text(value: object, limit: int) -> str | None:
    if value is None:
        return None
    return clean_text(str(value))[:limit]


def prepare_rejected_rows(run_id: int, rejected: list) -> list:
    rows = []
    for item in rejected:
        rows.append({
            "run_id": run_id,
            "entity": item["entity"],
            "record_id": short_text(item["record_id"], MAX_RECORD_ID),
            "reason": short_text(item["reason"], MAX_REASON),
            "raw_record": json.dumps(clean_value(item["record"])),
        })
    return rows