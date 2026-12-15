import json
import time
from datetime import date, datetime
from pathlib import Path
import requests
from app.config import (MAX_RETRIES, PAGE_SIZE, RAW_DATA_DIR, REQUEST_TIMEOUT_SECONDS, SOURCE_API_URL)
from app.utils.logger import get_logger
from etl.files import create_run_folder

logger = get_logger("extract")

ENDPOINTS = ["products", "customers", "carts"]

class ExtractError(Exception):
    pass

def get_page(endpoint: str, skip: int, limit: int) -> dict:
    url = SOURCE_API_URL + "/" + endpoint
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.get(
                url,
                params={"skip": skip, "limit": limit},
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            if response.status_code != 200:
                raise ExtractError("Status " + str(response.status_code) + " from " + endpoint)
            data = response.json()
            if (not isinstance(data, dict) or not isinstance(data.get(endpoint), list)
                    or not isinstance(data.get("total"), int)):
                raise ExtractError("Unexpected response shape from " + endpoint)
            return data
        except (requests.RequestException, ValueError, ExtractError) as error:
            last_error = error
            reason = str(error) if isinstance(error, ExtractError) else type(error).__name__
            logger.warning("Attempt %s of %s failed for %s: %s",
                           attempt, MAX_RETRIES, endpoint, reason)
            if attempt < MAX_RETRIES:
                time.sleep(attempt)
    raise ExtractError("Could not get " + endpoint + " after "
                       + str(MAX_RETRIES) + " attempts") from last_error

def get_all_records(endpoint: str) -> tuple[list, int]:
    records = []
    skip = 0
    while True:
        page = get_page(endpoint, skip, PAGE_SIZE)
        records.extend(page[endpoint])
        skip += PAGE_SIZE
        if skip >= page["total"]:
            break
    return records, page["total"]


def save_raw(endpoint: str, records: list, total: int, extracted_at: datetime, folder: Path) -> None:
    content = {
        "endpoint": endpoint,
        "extracted_at": extracted_at.isoformat(),
        "total": total,
        "records": records,
    }
    with open(folder / (endpoint + ".json"), "w", encoding="utf-8") as file:
        json.dump(content, file, indent=2)


def extract_all(run_id: int, run_date: date) -> tuple[dict, dict]:
    folder = create_run_folder(RAW_DATA_DIR, run_date, run_id)
    extracted = {}
    summary = {}
    for endpoint in ENDPOINTS:
        started = datetime.now()
        records, total = get_all_records(endpoint)
        save_raw(endpoint, records, total, started, folder)
        extracted[endpoint] = records
        summary[endpoint] = {"count": len(records), "extracted_at": started.isoformat()}
        logger.info("Extracted %s %s records", len(records), endpoint)
    return extracted, summary