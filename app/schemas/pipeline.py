from datetime import datetime
from typing import Any
from pydantic import BaseModel
from app.schemas.common import DecimalNumber

class RunStarted(BaseModel):
    run_id: int
    status: str
    message: str

class PipelineRun(BaseModel):
    run_id: int
    status: str
    load_type: str
    source: str
    started_at: datetime | None
    ended_at: datetime | None
    duration_seconds: DecimalNumber | None
    extracted_count: int
    valid_count: int
    rejected_count: int
    inserted_count: int
    updated_count: int
    unchanged_count: int
    deleted_count: int
    error_message: str | None
    heartbeat_at: datetime | None
    load_committed_at: datetime | None
    raw_folder: str | None
    processed_folder: str | None
    rejected_folder: str | None

class PipelineStatus(BaseModel):
    message: str | None = None
    is_running: bool | None = None
    latest_run: PipelineRun | None = None

class RunPage(BaseModel):
    total: int
    skip: int
    limit: int
    items: list[PipelineRun]

class RejectedRecord(BaseModel):
    rejected_id: int
    run_id: int
    entity: str
    record_id: str | None
    reason: str
    raw_record: Any
    created_at: datetime

class RejectedPage(BaseModel):
    total: int
    skip: int
    limit: int
    items: list[RejectedRecord]