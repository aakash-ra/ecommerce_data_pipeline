# Ecommerce Data Pipeline

A small ETL (Extract, Transform, Load) project. It reads products, customers and carts from a source API, cleans the data with Pandas, stores it in PostgreSQL, and serves it through a REST API. A scheduler runs the whole pipeline every 30 minutes.

The pipeline protects itself against overlapping runs, crashes and bad data. It keeps money values exact (Decimal), loads data in batches with a hash comparison, deletes records that were removed from the source, saves the files of every run in its own folder, and needs an API key to start or inspect a run.

## How it works

```
Source API (port 8001)
      |
      |  Extract: paged JSON, timeouts, retries  ->  data/raw/<date>/run_<id>/
      v
Transform (Pandas + Decimal): clean, remove duplicates, validate
      |   ->  data/processed/<date>/run_<id>/   (CSV + Parquet)
      |   ->  data/rejected/<date>/run_<id>/    (bad records with reasons)
      v
Load (one transaction): staging tables in batches -> hash compare -> insert / update / skip
      |                 -> delete records that are gone from the source -> commit
      v
PostgreSQL (database ecommerce_data_pipeline)
      |
      v
Pipeline API (port 8000): products, customers, carts, pipeline runs, analytics

Every run: advisory lock (one run at a time) + heartbeat every 30 seconds + time limit
Scheduler: runs Extract -> Transform -> Load every 30 minutes
```

Rejected records are also saved in the `rejected_records` table, and every run is saved in the `pipeline_runs` table together with the folders of its files.

## Tech stack

Python 3.12, FastAPI, Pydantic (response models), Uvicorn, SQLAlchemy (connection and plain SQL), psycopg 3, PostgreSQL, Pandas, PyArrow (Parquet), Requests, APScheduler, pytest, Postman. Exact versions are pinned in `requirements.txt` and `requirements-dev.txt`.

## Project structure

```
source_api/        Source API (port 8001): main.py, seed_data.py, data/ (JSON files it serves)
etl/               extract.py, transform.py, load.py, pipeline.py, files.py, rejected.py, scheduler.py
app/               Pipeline API (port 8000)
    main.py        FastAPI app, /health, safe error handlers, tables are prepared at start
    config.py      Reads settings from .env
    database.py    Database connection and table creation
    security.py    API key check (X-API-Key header)
    routers/       products, customers, carts, pipeline, analytics
    schemas/       Pydantic response models
    services/      query_service.py (helper functions for SQL queries)
    utils/         logger.py
data/              raw/, processed/, rejected/ (date folder, then one folder per run)
sql/               schema.sql (tables), analytics.sql (analytics queries)
tests/             conftest.py and the test files (see "Tests")
docs/              diagrams, Postman collection, correction summary, demonstration, screenshots
logs/              pipeline.log (created at run time, not committed)
.env.example       Example settings (copy to .env)
pytest.ini, requirements.txt, requirements-dev.txt, pytest_report.txt
```

## Setup (Windows, PowerShell)

1. Install Python 3.12 and PostgreSQL.
2. Create the virtual environment and install the packages:

```
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

3. In pgAdmin, create two empty databases: `ecommerce_data_pipeline` and `test_ecommerce_data_pipeline`.
4. Copy the example settings:

```
Copy-Item .env.example .env
```

5. Create your own API key and write it in `.env` after `API_KEY=` (no spaces, no quotes):

```
python -c "import secrets; print(secrets.token_urlsafe(24))"
```

6. Fill in your database values in `.env`.

The `.env` file holds your real database password and API key. It is in `.gitignore` and must never be committed.

## Settings (.env)

| Variable | Meaning |
|---|---|
| DB_HOST, DB_PORT, DB_USER, DB_PASSWORD | PostgreSQL connection |
| DB_NAME | Database for the pipeline: ecommerce_data_pipeline |
| TEST_DB_NAME | Separate database used only by the tests: test_ecommerce_data_pipeline |
| SOURCE_API_URL | Where the source API runs: http://127.0.0.1:8001 |
| REQUEST_TIMEOUT_SECONDS | Seconds to wait for one source API request (10) |
| MAX_RETRIES | Attempts for each request before the run fails (3) |
| PAGE_SIZE | Records requested per page (20) |
| LOW_STOCK_THRESHOLD | A product is low stock when stock is below this number (10) |
| SCHEDULE_INTERVAL_MINUTES | Minutes between scheduled runs (30) |
| HEARTBEAT_INTERVAL_SECONDS | A running pipeline writes a heartbeat this often (30) |
| HEARTBEAT_STALE_SECONDS | A run with no heartbeat for this long, and no lock holder, counts as abandoned (300) |
| PIPELINE_TIMEOUT_MINUTES | Time limit of one run (120) |
| API_KEY | The key for the protected endpoints. Both APIs read it from `.env` when they start |

If you change `.env`, stop both APIs (Ctrl+C) and start them again. They read `.env` only at start.

## How to run

Use a separate PowerShell window for each command. Run all of them from the project folder.

**1. Source API** (must be running before the pipeline):

```
.\venv\Scripts\python.exe -m uvicorn source_api.main:app --port 8001 --reload
```

Docs: http://127.0.0.1:8001/docs

**2. Pipeline API:**

```
.\venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload
```

Docs: http://127.0.0.1:8000/docs. The tables are created or updated when the API starts, and again when a run starts.

**3. Run the pipeline.** Open http://127.0.0.1:8000/docs, press **Authorize**, paste your API key and press **Authorize** again. Then use `POST /pipeline/run` (`load_type` is `incremental` or `full`). It returns 202 and a `run_id`. Check the result with `GET /pipeline/history/{run_id}`.

**4. Scheduler** (optional, runs the pipeline now and then every 30 minutes; stop it with Ctrl+C):

```
.\venv\Scripts\python.exe -m etl.scheduler
```

**5. Tests:**

```
.\venv\Scripts\python.exe -m pytest -v
```

The tests use the separate test database (`TEST_DB_NAME`) and clear its tables between tests, so they do not touch the real database. The source API does not need to be running because the tests replace it with fake data. The last result is saved in `pytest_report.txt` (194 passed).

Logs are written to `logs/pipeline.log`. They contain counts, ids, paths and error type names, never passwords, keys or customer data.

## Authentication

| Where | Protected endpoints | Open endpoints |
|---|---|---|
| Pipeline API (8000) | every `/pipeline/...` endpoint: run, status, history, rejected records | `/health`, products, customers, carts, analytics |
| Source API (8001) | every `/admin/...` endpoint: add product, change price, simulate | products, customers, carts (the pipeline reads these) |

- Send the key in the header `X-API-Key`. The value is `API_KEY` from `.env`.
- Without a key, or with a wrong key, the answer is **401** `{"detail": "Invalid or missing API key"}`.
- If `API_KEY` is not set in `.env`, every protected request is refused.
- The key is compared in constant time and is never written to the logs.
- In Swagger use the **Authorize** button. In Postman set the collection variable `api_key` (current value only); the Pipeline folder and the Admin folder send it automatically.
- Swagger shows a "Curl" box that contains your real key. Do not share screenshots of it.
- One shared key is used for both APIs.

## Source API

The source API serves fake ecommerce data from three JSON files in `source_api/data/`.

| Endpoint | Records |
|---|---|
| GET /products | 104 (100 good, 4 dirty) |
| GET /customers | 54 (50 good, 4 dirty) |
| GET /carts | 54 (50 good, 4 dirty) |

Each endpoint accepts `skip` (default 0) and `limit` (default 20, from 1 to 100). It returns `total`, `skip`, `limit` and the list of records under `products`, `customers` or `carts`.

Dirty records added on purpose, to test the cleaning:

| Data | Dirty records |
|---|---|
| Products | a duplicate of product 5; product 101 with a negative price; product 102 with no name; product 103 with the price "free" |
| Customers | a duplicate of customer 10; customer 51 with an invalid email; customer 52 with no first name; customer 53 with a messy name (cleaned and accepted) |
| Carts | a duplicate of cart 3; cart 51 for the unknown customer 999; cart 52 with the unknown product 9999; cart 53 with a negative quantity |

So a normal run extracts 212 records, accepts 201 and rejects 11.

**Changing data and simulating failures** (use http://127.0.0.1:8001/docs; these endpoints need the API key):

- `POST /admin/add-product` adds a new product. The next incremental run inserts it.
- `PUT /admin/products/{product_id}/price` changes a price. The next incremental run updates it.
- `POST /admin/simulate?mode=error` makes every request return 500.
- `POST /admin/simulate?mode=slow` makes every response wait 15 seconds, which is longer than `REQUEST_TIMEOUT_SECONDS`, so the request times out.
- `POST /admin/simulate?mode=flaky&count=2` makes the first 2 requests fail and then works normally.
- `POST /admin/simulate?mode=normal` goes back to normal. The simulation also resets when the source API restarts.

**Reset the source data** (recreates the three JSON files with the same data, because the random seed is fixed, and removes changes made through `/admin`):

```
.\venv\Scripts\python.exe source_api\seed_data.py
```

## ETL steps

**Extract** (`etl/extract.py`)

- Reads products, customers and carts page by page (`PAGE_SIZE`) until all records are read.
- Each request has a timeout (`REQUEST_TIMEOUT_SECONDS`) and is tried up to `MAX_RETRIES` times, waiting a little longer after each failed attempt.
- It checks the HTTP status and the shape of the response.
- If a page still fails after all attempts, the run is marked FAILED.
- The raw JSON is saved in the folder of the run, `data/raw/<date>/run_<id>/` (products.json, customers.json, carts.json), with the endpoint name, the extraction time, the total and the records.

**Transform** (`etl/transform.py`)

- Cleans the data with Pandas, removes duplicates and validates every record (see "Validation").
- Good records are saved as CSV and Parquet in `data/processed/<date>/run_<id>/`.
- Bad records are saved with the reason in `data/rejected/<date>/run_<id>/rejected_records.json` and in the `rejected_records` table.

**Load** (`etl/load.py`)

- Writes the clean data into PostgreSQL in one transaction (see "Loading and the hash").

## Money (Decimal)

- All money values are calculated with Python `Decimal`, never with `float`.
- Rounding is always ROUND_HALF_UP, to the scale of the database column: price, discounted price, stock value and cart totals to 2 decimals, discount percentage to 2 decimals, rating to 1 decimal. Extra decimals in the source are rounded silently.
- The database columns are `NUMERIC`. Values are written and read back as `Decimal`, so nothing is lost on the way.
- `discounted_price` = price x (100 - discount) / 100, rounded. `stock_value` = price x stock. The total of a cart item = quantity x discounted price, and `cart_total` is the sum of its items.
- The API returns these values as plain JSON numbers.

## Validation

A record that fails a check is rejected with a reason. The pipeline does not fail because of bad records; they are saved in `rejected_records` and in the rejected folder of the run.

| Check | Example reasons |
|---|---|
| Structure | `invalid record structure` (not an object), `missing field: price`, `invalid item`, `cart has no items` |
| Ids | `invalid type: id` (text, decimal or boolean), `invalid id` (0, negative, or above 2147483647) |
| Booleans are not numbers | `invalid type: id`, `invalid type: stock` |
| Numbers | `invalid number: price` (NaN or Infinity), `invalid type: price` (text such as "free"), `negative price`, `negative stock`, `negative quantity`, `zero quantity` |
| Ranges | `invalid discount_percentage` (outside 0 to 100), `invalid rating` (outside 0 to 5) |
| Too big for the database | `price too large`, `stock too large`, `quantity too large`, `stock value too large`, `item total too large`, `cart total too large`, `total quantity too large` |
| Text length | `name too long`, `email too long` and the same for the other text fields |
| Optional fields with a wrong type | `invalid type: brand` |
| Duplicates | `duplicate id`, `duplicate email`, `duplicate product in cart` |
| Links between data | `unknown customer`, `unknown product` |

Rejected records are cleaned before they are saved: NUL characters and broken characters are removed, NaN and Infinity are written as text, the record id is cut to 50 characters and the reason to 255 characters.

## Data rules (our own decisions)

The task did not define these rules, so these are the choices made in this project.

- **Required fields.** Products need id, name, category, price and stock. Customers need id, first name, last name and a valid email. A record missing a required field is rejected. Optional product fields get defaults: brand "Unknown", discount 0, rating empty.
- **Duplicates.** If an id appears twice, the first record is kept and the later one is rejected. A customer whose email is already used is rejected.
- **Carts.** A cart is rejected completely if one of its items is bad (unknown product, negative or zero quantity) or its customer does not exist.
- **Low stock.** A product is low stock when its stock is below `LOW_STOCK_THRESHOLD` (10).
- **Cart amounts are not sales.** Money in carts is not confirmed revenue, and the analytics endpoint says so.

## Loading and the hash

The source API sends no "updated at" time, so every saved row gets a `record_hash`. It is the SHA-256 of the row written as canonical JSON (keys sorted, no spaces, Decimal written as plain text). The same record always gives the same hash, and a changed record gives a different one.

Each load runs in **one database transaction**:

1. The clean rows of each table are copied into a temporary staging table, in batches of 500. The old rows and their hashes are never read into Python memory.
2. In SQL, the staged rows are compared with the saved rows by key and hash: new rows are **inserted**, rows with a different hash are **updated**, rows with the same hash are **left alone** (unchanged).
3. For an incremental load, rows that are no longer in the source are **deleted** (see "Deletion policy").
4. The transaction saves a `load_committed_at` marker and the counts in `pipeline_runs`, and commits. If anything fails, everything is rolled back and the old data stays.

**Full load** deletes all rows of the four data tables (cart_items, carts, customers, products) and loads everything again, in the same transaction.

### Deletion policy

After every successful run the database equals the valid data of the source.

- A product, customer, cart or cart item that was removed from the source is **deleted** from the database (cart items first, then carts, then customers and products). Because removed cart items are deleted, they no longer affect the analytics.
- The history is not lost: the number of deleted rows is saved as `deleted_count` in the run history, and the files of every run stay in their own folders.
- **Safety rule:** if an incremental load gets 0 valid rows for a table that has rows in the database, the run is FAILED with the message "Source returned 0 valid ... Nothing was deleted". This stops an empty or broken source from wiping the data. A full load is allowed to replace the data with an empty source.

## Run files

Every run writes its files into its own folder, so a run never overwrites another run:

```
data/raw/2026-12-15/run_20/         products.json, customers.json, carts.json
data/processed/2026-12-15/run_20/   products/customers/carts/cart_items as .csv and .parquet
data/rejected/2026-12-15/run_20/    rejected_records.json
```

- The folders are created with the run id. If a folder already exists, the run fails instead of overwriting it.
- The three paths are saved in `pipeline_runs` (`raw_folder`, `processed_folder`, `rejected_folder`) and shown by `GET /pipeline/history` and `GET /pipeline/history/{run_id}`, so every run can be traced to its files.
- The sample folders in the repository come from demonstration runs.

## Run statuses

| Status | Meaning |
|---|---|
| PENDING | The run was created and has not started yet |
| RUNNING | The run is working |
| SUCCESS | Finished and loaded, no rejected records |
| PARTIAL_SUCCESS | The data is loaded, but some records were rejected, or the rejected records could not be saved to the database (the error message says so), or the run was interrupted after its data was saved |
| FAILED | Stopped with an error and nothing was loaded. The saved message has no passwords or customer data |

The status always matches what is committed in the database: SUCCESS and PARTIAL_SUCCESS mean the load was committed, FAILED means it was rolled back.

### Concurrency, heartbeat, time limit and recovery

- **One run at a time.** A run holds a PostgreSQL advisory lock for its whole duration, and the `one_active_run` index allows only one PENDING or RUNNING row. A second `POST /pipeline/run` returns 409, and the scheduler skips its turn and logs a warning.
- **Heartbeat.** While a run works, a background thread writes `heartbeat_at` every `HEARTBEAT_INTERVAL_SECONDS` (30).
- **Long runs are safe.** A run is never marked failed just because it is old. It counts as abandoned only when its heartbeat is older than `HEARTBEAT_STALE_SECONDS` (300) and nobody holds the lock. A run that works for more than 30 minutes with a fresh heartbeat is left alone.
- **Time limit.** `PIPELINE_TIMEOUT_MINUTES` (120) is checked after extract and after transform. A run over the limit is FAILED with "Run stopped: time limit of ... minutes passed". The load is never cut in the middle.
- **Recovery.** When a new run starts, abandoned runs are cleaned up: if the data of the abandoned run was already committed it becomes PARTIAL_SUCCESS, otherwise FAILED ("Run was abandoned (no heartbeat and no lock holder)").
- **Rejected records could not be saved.** The data stays loaded, the status is PARTIAL_SUCCESS and the error message says that the rejected records are only in the rejected folder of the run.

## Scheduler

`etl/scheduler.py` uses APScheduler. It runs the pipeline once when it starts and then every `SCHEDULE_INTERVAL_MINUTES` (30). The job allows only one running copy (`max_instances=1`), so runs never overlap. If a scheduled run fails, the scheduler keeps going and tries again at the next time.

## Pipeline API endpoints

Swagger docs: http://127.0.0.1:8000/docs. All answers use Pydantic response models, so Swagger shows the exact shape of every answer and every error.

| Method | Path | Key | What it does |
|---|---|---|---|
| GET | /health | no | Checks that the API and the database are up |
| GET | /products | no | List of products. Optional `category`, `skip` (0), `limit` (10, from 1 to 100) |
| GET | /products/statistics | no | Totals, average, minimum and maximum price, stock and inventory value, plus a summary per category |
| GET | /products/low-stock | no | Products with stock below `LOW_STOCK_THRESHOLD` |
| GET | /products/{product_id} | no | One product |
| GET | /customers | no | List of customers. Optional `skip`, `limit` |
| GET | /customers/{customer_id} | no | One customer |
| GET | /customers/{customer_id}/carts | no | The carts of one customer, with their items |
| GET | /carts | no | List of carts. Optional `skip`, `limit` |
| GET | /carts/{cart_id} | no | One cart with its items and `cart_total` |
| POST | /pipeline/run | **yes** | Starts a run. `load_type` is `incremental` (default) or `full`. Returns 202 and a `run_id` |
| GET | /pipeline/status | **yes** | The latest run, and whether a run is active now |
| GET | /pipeline/history | **yes** | List of past runs. Optional `skip`, `limit` |
| GET | /pipeline/history/{run_id} | **yes** | Details of one run: counts, heartbeat, commit time and run folders |
| GET | /pipeline/rejected-records | **yes** | Rejected records with reasons. Optional `run_id`, `entity` (products, customers or carts), `skip`, `limit` |
| GET | /analytics/summary | no | Number of products, customers and carts, and the total inventory stock value |
| GET | /analytics/top-products-by-price | no | The 10 most expensive products |
| GET | /analytics/top-products-by-cart-quantity | no | The 10 products with the highest total quantity in carts |
| GET | /analytics/customer-cart-amounts | no | Number of carts and total cart amount per customer (cart amounts are not confirmed revenue) |

List endpoints return the `total` number of records and a list of `items`.

Status codes: 200 OK, 202 run accepted, 401 missing or wrong API key, 404 not found, 409 a run is already active, 422 invalid input (for example `skip=-1`, a text id, or a wrong `load_type`), 500 unexpected error (the answer is only `{"detail": "Internal server error"}`; the log gets the error type, never its text), 503 the database cannot be reached (`{"detail": "Database unavailable"}`).

The SQL behind the analytics, statistics and low-stock endpoints is in `sql/analytics.sql`, so each result can be checked in pgAdmin.

## Tests

`python -m pytest -v` runs **194 tests**, all passing (`pytest_report.txt`): the 77 original tests and 117 new ones.

| Topic | Test files (number of tests) |
|---|---|
| Original tests | test_apis (25), test_extract (11), test_transform (23), test_load (9), test_pipeline (9) |
| Decimal money | test_decimal_money (5) |
| Validation and numbers | test_validation (7), test_numbers (9) |
| Run folders and file versioning | test_run_folders (5), test_file_versioning (5), test_response_shape (2) |
| Concurrency, long runs, heartbeat, time limit | test_concurrency (5), test_heartbeat (5), test_timeout (4) |
| Hash, batch loading, deletion sync | test_genuine_hash (7), test_staging_load (4), test_deletion_sync (7) |
| Transactions and recovery | test_partial_recovery (4), test_rejected_failure (2), test_rejected_rows (7) |
| API: authentication, docs, errors, logs | test_authentication (17), test_source_admin_auth (5), test_swagger_docs (5), test_exception_handling (5), test_sensitive_info (5), test_startup (2) |

A few lines in five of the original test files were adjusted because the task changed the behavior they check (run folders, the `deleted` count, heartbeat-based recovery). No original test was removed or weakened. The adjustments are listed in `docs/correction_summary.md`.

## Limitations

- One shared API key protects both APIs. There are no users and no roles.
- The time limit is checked between the steps (after extract and after transform), not inside a step. A load that has started is never cut.
- Deleted records are removed for good (hard delete). The history is only in the run folders and the run counts.
- An incremental load with an empty source for a table that has data fails on purpose. To empty the data, use a full load.
- A run is started inside the API process. If the API is stopped during a run, that run stays RUNNING until its heartbeat is older than `HEARTBEAT_STALE_SECONDS`; the next run then cleans it up.
- On Windows, stopping uvicorn with `Ctrl + C` can print a long "KeyboardInterrupt" text. It is only the stop message. Check with `Get-NetTCPConnection -LocalPort 8000 -State Listen` that no old server still runs, because an old server keeps its old settings.
- The scheduler runs in a PowerShell window. If the window is closed, the scheduling stops. `Ctrl + C` can be slow to stop it while it waits for its next run.
- Cart totals are what customers put in their carts. They are not confirmed sales.

## Diagrams

ETL architecture:

![ETL architecture diagram](docs/architecture_diagram.png)

Database ER diagram:

![ER diagram](docs/er_diagram.png)

## Deliverables

| Deliverable | Where |
|---|---|
| Updated GitHub repository | https://github.com/aakash-ra/ecommerce_data_pipeline |
| Correction summary with affected files | `docs/correction_summary.md` |
| Demonstration of the corrected functionality | `docs/demonstration.md` |
| Pytest report | `pytest_report.txt` (194 passed) |
| README | This file |
| Postman collection | `docs/ecommerce_data_pipeline.postman_collection.json` |
| ETL architecture diagram | `docs/architecture_diagram.png` |
| ER diagram | `docs/er_diagram.png` |
| Database schema | `sql/schema.sql` |
| Analytics queries | `sql/analytics.sql` |
| Raw, processed and rejected sample files | `data/raw/`, `data/processed/`, `data/rejected/` (one folder per run) |
| Scheduler configuration | `etl/scheduler.py`, interval set by `SCHEDULE_INTERVAL_MINUTES` in `.env` |
| Screenshots | `docs/screenshots/` (listed below) |

## Screenshots

All screenshots are in `docs/screenshots/`.

| File | Shows |
|---|---|
| `demo1_swagger_authorise.png` | Swagger page of the pipeline API with the Authorize button and the locked `/pipeline` endpoints |
| `demo2_run_without_key_401_error.png` | `POST /pipeline/run` without a key: 401 |
| `demo3_run_with_key_202_success.png` | `POST /pipeline/run` with the key: 202 and a `run_id` |
| `demo4_run_details_run_20.png` | `GET /pipeline/history/20`: counts, heartbeat, commit time and run folders |
| `demo5_run_folders.png` | One folder per run in `data/raw/<date>/` |
| `demo6_rejected_records.png` | `GET /pipeline/rejected-records` with the reasons |
| `demo7_second_run_refused_409.png` | A second run started at the same time is refused with 409 |
| `pytest_all_testcases_passed.png` | All 194 tests passed |
| `swagger_source_api.png` | Swagger page of the source API |
| `pgadmin_ecomm_project_tables.png` | The six tables in pgAdmin |
| `DB_pgadmin_status_check.png` | Run statuses in the `pipeline_runs` table |
| `postman_source_products_first_page.png` | Postman: source API products, 200 |
| `health_check_postman.png` | Postman: pipeline API health check, 200 |
| `postman_invalid_limit_check_422.png` | Postman: invalid limit, 422 |
| `scheduler_running.png` | The scheduler running a pipeline run |
