# Task 003 Corrections: demonstration

All screenshots were taken from the real running system: the Source API on port 8001, the Pipeline API on port 8000, PostgreSQL and the real database `ecommerce_data_pipeline`. The results of the automated tests are in `pytest_report.txt`.

## 1. API key (A.7)

The pipeline endpoints are locked. The Swagger page shows the Authorize button and a lock on every `/pipeline` endpoint.

![Swagger page with Authorize and locked pipeline endpoints](screenshots/demo1_swagger_authorise.png)

Starting a run **without** the key is refused with 401:

![POST /pipeline/run without a key: 401](screenshots/demo2_run_without_key_401_error.png)

After pressing Authorize and entering the key, the same request is accepted with 202 and a `run_id`:

![POST /pipeline/run with the key: 202](screenshots/demo3_run_with_key_202_success.png)

The Source API `/admin` endpoints and the Postman collection use the same key (see `docs/ecommerce_data_pipeline.postman_collection.json`).

## 2. A run with its counts, heartbeat and run folders (A.2, A.3, A.4, A.6)

Run 20 in the run history. It shows the counts (212 extracted, 201 valid, 11 rejected, 0 inserted, 0 updated, 327 unchanged, 0 deleted), the heartbeat time, the time the load was committed, and the three folders where the files of this run are saved:

![GET /pipeline/history/20](screenshots/demo4_run_details_run_20.png)

The status is PARTIAL_SUCCESS because 11 records were rejected. The data itself was loaded and committed.

Every run keeps its own folder, so nothing is overwritten:

![One folder per run](screenshots/demo5_run_folders.png)

## 3. Unchanged records are not updated again (A.3)

The same source data was loaded in three runs:

| Run | Inserted | Updated | Unchanged | Why |
|---|---|---|---|---|
| 18 | 0 | 327 | 0 | The first run after the corrections. All 327 saved rows were rewritten once, because the new canonical hash differs from the hash saved by the older version of the code |
| 19 | 0 | 0 | 327 | Nothing changed in the source, so nothing was written |
| 20 | 0 | 0 | 327 | Same again: the hash is stable |

## 4. Rejected records with reasons (A.5)

Invalid records are rejected with a reason and saved. The run does not fail:

![GET /pipeline/rejected-records](screenshots/demo6_rejected_records.png)

## 5. Two runs at the same time (A.2)

A run was started and a second one was requested right after it. The first was accepted (202) and the second was refused with 409 because a run is already active:

![Second run refused with 409](screenshots/demo7_second_run_refused_409.png)

## 6. All tests pass (A.8)

![194 tests passed](screenshots/pytest_all_testcases_passed.png)

## 7. Database diagram

The ER diagram now shows the new `pipeline_runs` columns (`heartbeat_at`, `load_committed_at`, `deleted_count`, `raw_folder`, `processed_folder`, `rejected_folder`):

![ER diagram](er_diagram.png)

## 8. Shown by automated tests

These behaviors are proven by named tests, which all pass in `pytest_report.txt`:

| Behavior | Test |
|---|---|
| A removed cart item is deleted and the analytics follow | `test_deletion_sync.py::test_removed_cart_item_is_deleted_and_analytics_follow` |
| An empty source does not wipe the data | `test_deletion_sync.py::test_empty_source_is_refused_on_incremental_load` |
| A long-running pipeline is not marked failed | `test_concurrency.py::test_long_running_run_is_not_marked_failed` |
| An abandoned run is recovered | `test_partial_recovery.py::test_crash_after_the_data_was_saved_is_recovered_as_partial_success`, `test_pipeline.py::test_stale_run_is_cleared_automatically` |
| A failed load is rolled back | `test_partial_recovery.py::test_failed_load_leaves_no_marker_and_no_data` |
| A failure while saving rejected records keeps the loaded data | `test_rejected_failure.py::test_rejected_storage_failure_keeps_the_loaded_data` |
| A run over the time limit stops before loading | `test_timeout.py::test_run_that_takes_too_long_is_stopped_before_loading` |
| Rows are loaded in batches and old hashes are not read into memory | `test_staging_load.py::test_rows_are_loaded_in_batches`, `test_existing_rows_and_hashes_are_not_read_into_memory` |
| Money is exact | `test_decimal_money.py` |
| The admin endpoints of the Source API need the key | `test_source_admin_auth.py` |
