from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from app.services.query_service import fetch_all, fetch_one
from etl.pipeline import AlreadyRunningError, create_run, run_pipeline
router = APIRouter(prefix="/pipeline", tags=["pipeline"])

RUN_COLUMNS = ("run_id, status, load_type, source, started_at, ended_at, duration_seconds, " "extracted_count, valid_count, rejected_count, inserted_count, " "updated_count, unchanged_count, error_message")


@router.post("/run", status_code=202)
def trigger_run(background_tasks: BackgroundTasks, load_type: str = Query("incremental", pattern="^(incremental|full)$")):
    load_type = load_type.upper()
    try:
        run_id = create_run(load_type)
    except AlreadyRunningError:
        raise HTTPException(status_code=409, detail="A pipeline run is already in progress")
    background_tasks.add_task(run_pipeline, run_id, load_type)
    return {"run_id": run_id, "status": "PENDING", "message": "Check GET /pipeline/history/" + str(run_id) + " for progress"}


@router.get("/status")
def pipeline_status():
    latest = fetch_one("SELECT " + RUN_COLUMNS + " FROM pipeline_runs " "ORDER BY run_id DESC LIMIT 1")
    if latest is None:
        return {"message": "The pipeline has not run yet"}
    return {"is_running": latest["status"] in ("PENDING", "RUNNING"), "latest_run": latest}


@router.get("/history")
def pipeline_history(skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=100)):
    total = fetch_one("SELECT COUNT(*) AS count FROM pipeline_runs")["count"]
    items = fetch_all("SELECT " + RUN_COLUMNS + " FROM pipeline_runs " "ORDER BY run_id DESC LIMIT :limit OFFSET :skip", {"skip": skip, "limit": limit})
    return {"total": total, "skip": skip, "limit": limit, "items": items}


@router.get("/history/{run_id}")
def pipeline_run_detail(run_id: int):
    run = fetch_one("SELECT " + RUN_COLUMNS + " FROM pipeline_runs WHERE run_id = :run_id", {"run_id": run_id})
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.get("/rejected-records")
def rejected_records(run_id: int | None = None, entity: str | None = None, skip: int = Query(0, ge=0), limit: int = Query(10, ge=1, le=100)):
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