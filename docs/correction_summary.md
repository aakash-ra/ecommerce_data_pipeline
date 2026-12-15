# Task 003 Corrections: correction summary

Project: Ecommerce Data Pipeline (https://github.com/aakash-ra/ecommerce_data_pipeline)
Work done: 2026-12-14 and 2026-12-15
State before the corrections: commit `8af0402` (2026-12-11, 77 tests passing)
State after the corrections: **194 tests passing** (77 original + 117 new), see `pytest_report.txt`

This page lists, for every requirement of Part A, what was wrong, what was changed, which files were affected and which tests prove it. The demonstration with screenshots is in `docs/demonstration.md`.

## A.1 Decimal financial data

- **Before:** money was calculated with `float`, which gives rounding noise.
- **Now:** prices, discounted prices, stock values and cart totals are calculated with `Decimal`. Rounding is always ROUND_HALF_UP to the scale of the database column (2 decimals for money, 2 for discount percentage, 1 for rating). Extra decimals in the source are rounded silently. Values go into `NUMERIC` columns and come back as `Decimal`. The API returns plain JSON numbers.
- **Files:** `etl/transform.py`, `etl/load.py`, `app/schemas/common.py`
- **Tests:** `test_decimal_money.py` (5, includes discounted prices, cart totals and the Decimal-to-NUMERIC round trip), `test_numbers.py::test_extra_decimals_are_rounded_half_up`

## A.2 Concurrency, heartbeat, timeout, recovery

- **Before:** a run older than 30 minutes was marked failed even if it was still working.
- **Now:**
  - a run holds a PostgreSQL advisory lock for its whole duration, so two runs can never work at the same time (the second one gets 409);
  - a background thread writes `heartbeat_at` every `HEARTBEAT_INTERVAL_SECONDS` (30);
  - the time limit is configurable with `PIPELINE_TIMEOUT_MINUTES` (120) and is checked after extract and after transform; a load is never cut in the middle;
  - a run is "abandoned" only when its heartbeat is older than `HEARTBEAT_STALE_SECONDS` (300) and nobody holds the lock, so an active pipeline that works for more than 30 minutes is not marked failed;
  - abandoned runs are recovered when the next run starts: PARTIAL_SUCCESS if their data was already committed, otherwise FAILED.
- **Files:** `etl/pipeline.py`, `app/config.py`, `sql/schema.sql` (`heartbeat_at`), `.env.example`, `app/routers/pipeline.py`
- **Tests:** `test_concurrency.py` (5), `test_heartbeat.py` (5), `test_timeout.py` (4), `test_partial_recovery.py` (4), `test_pipeline.py::test_stale_run_is_cleared_automatically`

## A.3 Synchronization, hash, batch loading, deletion

- **Before:** the hash was not canonical, all existing hashes were read into memory, and rows removed from the source stayed in the database.
- **Now:**
  - the hash is the SHA-256 of canonical JSON (sorted keys, compact separators, Decimal as plain text), so the same record always gives the same hash;
  - each table is loaded through a temporary staging table in batches of 500, and the hash comparison is done in SQL. Existing rows and hashes are never loaded into memory;
  - unchanged records are not updated (run 19 and 20 of the demonstration: 327 unchanged, 0 updated);
  - **deletion policy (hard delete):** after every run the database equals the valid source data. Removed products, customers, carts and cart items are deleted, so outdated cart items no longer affect the analytics. The deleted number is saved as `deleted_count` in the run history, and the files of every run stay in their own folders;
  - **safety rule:** an incremental load that gets 0 valid rows for a table that has data fails with "Nothing was deleted". A full load is allowed to replace the data.
- **Files:** `etl/load.py`, `etl/pipeline.py`, `sql/schema.sql` (`deleted_count`), `app/routers/pipeline.py`, `app/schemas/pipeline.py`
- **Tests:** `test_genuine_hash.py` (7), `test_staging_load.py` (4), `test_deletion_sync.py` (7), `test_load.py` (adjusted)

## A.4 Transactions and recovery

- **Now:**
  - the load of all four tables is one transaction: everything is committed together or rolled back;
  - the transaction also saves a `load_committed_at` marker and the counts, so the run status always matches what is committed;
  - rejected records are saved after the commit. If saving them fails, the loaded data is kept, the status is PARTIAL_SUCCESS and the error message says the rejected records are only in the rejected folder;
  - a run that dies after its data was committed is recovered as PARTIAL_SUCCESS, not FAILED;
  - rejected records are cleaned before saving (NUL and broken characters removed, NaN and Infinity as text, id cut to 50 and reason to 255 characters).
- **Files:** `etl/load.py`, `etl/pipeline.py`, `etl/rejected.py` (new), `sql/schema.sql` (`load_committed_at`)
- **Tests:** `test_partial_recovery.py` (4, includes the rollback test), `test_rejected_failure.py` (2), `test_rejected_rows.py` (7)

## A.5 Validation

- **Now:** records with NaN or Infinity, invalid or negative ids, booleans used as numbers, wrong number types, too large values, unexpected structures, wrong optional field types, zero or negative quantities and too long texts are rejected with a reason. The pipeline does not fail because of them. Examples of reasons: `invalid number: price`, `invalid type: id`, `invalid record structure`, `zero quantity`, `price too large`.
- **Files:** `etl/transform.py`
- **Tests:** `test_validation.py` (7), `test_numbers.py` (9), `test_transform.py` (original 23, still passing)

## A.6 File versioning

- **Before:** the files of a day were overwritten by the next run of that day.
- **Now:** every run writes `data/raw/<date>/run_<id>/`, `data/processed/<date>/run_<id>/` and `data/rejected/<date>/run_<id>/`. The folder is created with the run id; if it already exists the run fails instead of overwriting it. The three paths are saved in `pipeline_runs` and shown in the run history, so every run can be traced to its files.
- **Files:** `etl/files.py` (new), `etl/extract.py`, `etl/transform.py`, `etl/pipeline.py`, `sql/schema.sql` (`raw_folder`, `processed_folder`, `rejected_folder`), `app/routers/pipeline.py`
- **Tests:** `test_run_folders.py` (5), `test_file_versioning.py` (5), `test_response_shape.py` (2)

## A.7 API, security and cleanup

- **Pydantic response models** for every endpoint (`app/schemas/`), and Swagger summaries, descriptions and documented errors (401, 404, 409, 422, 500).
- **Authentication:** header `X-API-Key`, value from `API_KEY` in `.env`. It protects every `/pipeline/...` endpoint of the Pipeline API (run, status, history, rejected records) and every `/admin/...` endpoint of the Source API. Wrong or missing key gives 401; if `API_KEY` is not set everything protected is refused. The check is constant-time and the key is never logged.
- **Exception handling:** an unexpected error gives `{"detail": "Internal server error"}` and the log keeps only the error type; a database that cannot be reached gives 503. The API also prepares its tables when it starts.
- **No sensitive information in logs:** the extract step logs only the error type for network errors. A test scans the code for passwords and keys and checks the logs.
- **Credentials only in environment variables:** `.env` is ignored by Git, `.env.example` has placeholders, and `logs/pipeline.log` is no longer tracked by Git.
- **Swagger docs and Postman collection** updated (the Pipeline folder and the Source API Admin folder send the key; 401 examples added).
- **Duplicate and unused imports** removed (`python -m pyflakes app etl tests source_api` prints nothing).
- **Files:** see the list below (`app/security.py`, `app/schemas/*`, `app/routers/*`, `app/main.py`, `source_api/main.py`, `etl/extract.py`, `.gitignore`, `.env.example`, Postman collection)
- **Tests:** `test_authentication.py` (17), `test_source_admin_auth.py` (5), `test_swagger_docs.py` (5), `test_exception_handling.py` (5), `test_sensitive_info.py` (5), `test_startup.py` (2)

## A.8 Tests

| Required test | Where |
|---|---|
| Decimal accuracy | `test_decimal_money.py` |
| Long-running pipeline | `test_concurrency.py::test_long_running_run_is_not_marked_failed` |
| Concurrent execution prevention | `test_concurrency.py::test_run_cannot_start_while_the_lock_is_held` |
| Abandoned run recovery | `test_partial_recovery.py`, `test_pipeline.py::test_stale_run_is_cleared_automatically` |
| Removed cart item sync | `test_deletion_sync.py::test_removed_cart_item_is_deleted_and_analytics_follow` |
| Invalid numeric values | `test_numbers.py`, `test_validation.py` |
| Record hash consistency | `test_genuine_hash.py` |
| Transaction rollback | `test_partial_recovery.py::test_failed_load_leaves_no_marker_and_no_data` |
| Rejected-record storage failures | `test_rejected_failure.py` |
| File versioning | `test_file_versioning.py`, `test_run_folders.py` |
| API authentication | `test_authentication.py`, `test_source_admin_auth.py` |
| Batch loading | `test_staging_load.py::test_rows_are_loaded_in_batches` |

All 77 original tests still exist and pass. **Lines changed in original tests**, only because the task changed the behavior they check (no test was removed and no assertion was weakened):

| File | What changed and why |
|---|---|
| `tests/test_apis.py` | the fake extract function accepts the new run arguments (A.6) |
| `tests/test_extract.py` | `save_raw` and `extract_all` take the run folder, run id and date; the file path has the `run_<id>` folder (A.6) |
| `tests/test_transform.py` | `transform_all` takes the run id and date; the file search pattern has one more folder level (A.6) |
| `tests/test_load.py` | the expected totals include `"deleted": 0` (A.3) |
| `tests/test_pipeline.py` | the fake extract accepts the run arguments (A.6); the old-run test uses `heartbeat_at` and expects the message "abandoned" instead of "stale" (A.2) |

## Affected files

**Added (A)**

| File | Purpose |
|---|---|
| `app/security.py` | API key check |
| `app/schemas/common.py, products.py, customers.py, carts.py, pipeline.py, analytics.py` | Pydantic response models |
| `etl/files.py` | per-run folders |
| `etl/rejected.py` | cleaning of rejected records before saving |
| `tests/test_authentication.py, test_concurrency.py, test_decimal_money.py, test_deletion_sync.py, test_exception_handling.py, test_file_versioning.py, test_genuine_hash.py, test_heartbeat.py, test_numbers.py, test_partial_recovery.py, test_rejected_failure.py, test_rejected_rows.py, test_response_shape.py, test_run_folders.py, test_sensitive_info.py, test_source_admin_auth.py, test_staging_load.py, test_startup.py, test_swagger_docs.py, test_timeout.py, test_validation.py` | 117 new tests |
| `docs/correction_summary.md`, `docs/demonstration.md` | this summary and the demonstration |
| `docs/screenshots/demo1_...` to `demo7_...` | demonstration screenshots |
| `data/raw/`, `data/processed/`, `data/rejected/` → `2026-12-15/run_18` to `run_21` | sample output of the demonstration runs, one folder per run |

**Modified (M)**

| File | What changed |
|---|---|
| `.env.example` | new settings: heartbeat, time limit, API key placeholder |
| `.gitignore` | ignores `.env`, `venv/`, caches and `logs/` |
| `app/config.py` | heartbeat, time limit and API key settings |
| `app/main.py` | API description, safe 500 and 503 handlers, tables prepared at start |
| `app/routers/products.py, customers.py, carts.py, analytics.py` | response models and Swagger docs |
| `app/routers/pipeline.py` | response models, API key on every endpoint, new run columns |
| `etl/extract.py` | per-run raw folder; logs only the error type |
| `etl/transform.py` | Decimal, validation, per-run folders |
| `etl/load.py` | canonical hash, staging in batches, deletion, transaction and commit marker |
| `etl/pipeline.py` | lock, heartbeat, time limit, recovery, counts and statuses |
| `sql/schema.sql` | new `pipeline_runs` columns: `heartbeat_at`, `load_committed_at`, `deleted_count`, `raw_folder`, `processed_folder`, `rejected_folder` |
| `source_api/main.py` | API key on the `/admin` endpoints |
| `tests/conftest.py` | the test client sends a test API key |
| `tests/test_apis.py, test_extract.py, test_load.py, test_pipeline.py, test_transform.py` | adjusted lines (table above) |
| `docs/ecommerce_data_pipeline.postman_collection.json` | API key variable, key on protected folders, 401 examples |
| `docs/architecture_diagram.png`, `docs/er_diagram.png` | redrawn for the corrected flow and the new `pipeline_runs` columns |
| `docs/screenshots/DB_pgadmin_status_check.png`, `docs/screenshots/pytest_all_testcases_passed.png` | retaken: run statuses in pgAdmin, and 194 tests passed |
| `README.md` | rewritten for the corrected pipeline |
| `pytest_report.txt` | new report: 194 passed |

**Deleted (D)**

| File | Why |
|---|---|
| `logs/pipeline.log` | log files are no longer tracked by Git (the file stays on disk and is ignored) |
| `docs/screenshots/swagger_pipeline_api.png`, `swagger_pipeline_run_history.png`, `swagger_pipeline_rejected_records_api.png` | outdated: they showed the API before the corrections (replaced by `demo1` to `demo7`) |

Not changed: the older sample folders `data/raw/`, `data/processed/` and `data/rejected/` → `2026-12-11` stay as they were.
