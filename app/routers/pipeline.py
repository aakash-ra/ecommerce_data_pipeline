from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from app.schemas.common import ErrorResponse
from app.schemas.pipeline import PipelineRun, PipelineStatus, RejectedPage, RunPage, RunStarted
from app.security import require_api_key
from app.services.query_service import fetch_all, fetch_one
from etl.pipeline import AlreadyRunningError, create_run, run_pipeline

router = APIRouter(prefix="/pipeline", tags=["pipeline"], dependencies=[Depends(require_api_key)], responses={401: {"model": ErrorResponse, "description": "Missing or wrong API key"}})

RUN_COLUMNS = ("run_id, status, load_type, source, started_at, ended_at, duration_seconds, " "extracted_count, valid_count, rejected_count, inserted_count, " "updated_count, unchanged_count, deleted_count, error_message, " "heartbeat_at, load_committed_at, raw_folder, processed_folder, rejected_folder")


@router.post("/run", status_code=202, response_model=RunStarted, summary="Start a pipeline run", responses={409: {"model": ErrorResponse, "description": "A run is already in progress"}})
def trigger_run(background_tasks: BackgroundTasks, load_type: str = Query("incremental", pattern="^(incremental|full)$")) -> dict:
    """Starts a run in the background and returns its run id. Needs the X-API-Key header."""
    load_type = load_type.upper()
    try:
        run_id = create_run(load_type)
    except AlreadyRunningError:
        raise HTTPException(status_code=409, detail="A pipeline run is already in progress")
    background_tasks.add_task(run_pipeline, run_id, load_type)
    return {"run_id": run_id, "status": "PENDING", "message": "Check GET /pipeline/history/" + str(run_id) + " for progress"}


@router.get("/status", response_model=PipelineStatus, response_model_exclude_unset=True,
            summary="Latest run and whether a run is active")
def pipeline_status() -> dict:
    """Returns the latest run and `is_running`. Before the first run it returns only a message."""
    latest = fetch_one("SELECT " + RUN_COLUMNS + " FROM pipeline_runs " "ORDER BY run_id DESC LIMIT 1")
    if latest is None:
        return {"message": "The pipeline has not run yet"}
    return {"is_running": latest["status"] in ("PENDING", "RUNNING"), "latest_run": latest}


@router.get("/history", response_model=RunPage, summary="Run history")
def pipeline_history(skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=100)) -> dict:
    """Returns one page of pipeline runs, newest first."""
    total = fetch_one("SELECT COUNT(*) AS count FROM pipeline_runs")["count"]
    items = fetch_all("SELECT " + RUN_COLUMNS + " FROM pipeline_runs " "ORDER BY run_id DESC LIMIT :limit OFFSET :skip", {"skip": skip, "limit": limit})
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@router.get("/history/{run_id}", response_model=PipelineRun, summary="Details of one run",
            responses={404: {"model": ErrorResponse, "description": "Run not found"}})
def pipeline_run_detail(run_id: int) -> dict:
    """Returns one run with its counts, status and the folders where its files are saved."""
    run = fetch_one("SELECT " + RUN_COLUMNS + " FROM pipeline_runs WHERE run_id = :run_id", {"run_id": run_id})
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.get("/rejected-records", response_model=RejectedPage, summary="Rejected records")
def rejected_records(run_id: int | None = None, entity: str | None = None, skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=100)) -> dict:
    """Returns rejected records with the reason. Filter by `run_id` and `entity` (products, customers or carts)."""
    conditions = []
    params = {}
    if run_id is not None:
        conditions.append("run_id = :run_id")
        params["run_id"] = run_id
    if entity:
        conditions.append("entity = :entity")
        params["entity"] = entity.strip().lower()
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    total = fetch_one("SELECT COUNT(*) AS count FROM rejected_records" + where, params)["count"]
    params["skip"] = skip
    params["limit"] = limit
    items = fetch_all("SELECT rejected_id, run_id, entity, record_id, reason, raw_record, ""created_at FROM rejected_records" + where + " ORDER BY rejected_id DESC LIMIT :limit OFFSET :skip", params)
    return {"total": total, "skip": skip, "limit": limit, "items": items}