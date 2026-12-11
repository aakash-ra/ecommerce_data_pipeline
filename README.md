# Ecommerce Data Pipeline

A small ETL (Extract, Transform, Load) project. It reads products, customers and carts from a source API, cleans the data with Pandas, stores it in PostgreSQL, and serves it through a REST API. A scheduler runs the whole pipeline every 30 minutes.

## How it works

```
Source API (port 8001)
      |
      |  Extract: paged JSON, timeouts, retries  ->  data/raw/<date>/
      v
Transform (Pandas): clean, remove duplicates, validate
      |   ->  data/processed/<date>/   (CSV + Parquet)
      |   ->  data/rejected/<date>/    (bad records with reasons)
      v
Load: upsert into PostgreSQL (database ecommerce_data_pipeline)
      |
      v
Pipeline API (port 8000): products, customers, carts, pipeline runs, analytics

Scheduler: runs Extract -> Transform -> Load every 30 minutes, one run at a time
```

Rejected records are also saved in the `rejected_records` table, and every run is saved in the `pipeline_runs` table.

## Tech stack

Python 3.12, FastAPI, Uvicorn, SQLAlchemy (connection and plain SQL), psycopg 3, PostgreSQL, Pandas, PyArrow (Parquet), Requests, APScheduler, pytest, Postman. Exact versions are pinned in `requirements.txt` and `requirements-dev.txt`.

## Project structure

```
source_api/        Source API (port 8001): main.py, seed_data.py, data/ (JSON files it serves)
etl/               extract.py, transform.py, load.py, pipeline.py, scheduler.py
app/               Pipeline API (port 8000)
    main.py        FastAPI app and /health
    config.py      Reads settings from .env
    database.py    Database connection and table creation
    routers/       products, customers, carts, pipeline, analytics
    services/      query_service.py (helper functions for SQL queries)
    utils/         logger.py
    models/        empty (plain SQL is used, no ORM models)
    schemas/       empty
data/              raw/, processed/, rejected/ (one folder per day)
sql/               schema.sql (tables), analytics.sql (analytics queries)
tests/             conftest.py and test_extract, test_transform, test_load, test_pipeline, test_apis
logs/              pipeline.log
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
4. Copy the example settings and fill in your own values:

```
Copy-Item .env.example .env
```

The `.env` file holds your real database password. It is in `.gitignore` and must never be committed.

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

Docs: http://127.0.0.1:8000/docs

**3. Run the pipeline.** Open http://127.0.0.1:8000/docs and use `POST /pipeline/run` (`load_type` is `incremental` or `full`). It returns 202 and a `run_id`. Check the result with `GET /pipeline/history/{run_id}`. The tables are created automatically by the first run, so run the pipeline once before using the other endpoints.

**4. Scheduler** (optional, runs the pipeline now and then every 30 minutes; stop it with Ctrl+C):

```
.\venv\Scripts\python.exe -m etl.scheduler
```

**5. Tests:**

```
.\venv\Scripts\python.exe -m pytest -v
```

The tests use the separate test database (`TEST_DB_NAME`) and clear its tables between tests, so they do not touch the real database. The source API does not need to be running because the tests replace it with fake data. The last result is saved in `pytest_report.txt` (77 passed).

Logs are written to `logs/pipeline.log`.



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

**Changing data and simulating failures** (use http://127.0.0.1:8001/docs):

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
- The raw JSON is saved in `data/raw/<date>/` (products.json, customers.json, carts.json) with the endpoint name, the extraction time, the total and the records. Files of the same day are overwritten.

**Transform** (`etl/transform.py`)

- Cleans the data with Pandas, removes duplicates and validates every record.
- Good records are saved as CSV and Parquet in `data/processed/<date>/`.
- Bad records are saved with the reason in `data/rejected/<date>/rejected_records.json` and in the `rejected_records` table.

**Load** (`etl/load.py`)

- Writes the clean data into PostgreSQL with an upsert (insert, or update if the record already exists), inside one transaction.

## Data rules (our own decisions)

The task did not define these rules, so these are the choices made in this project.

- **Required fields.** Products need id, name, category, price and stock. Customers need id, first name, last name and a valid email. A record missing a required field is rejected. Optional product fields get defaults: brand "Unknown", discount 0, rating empty.
- **Duplicates.** If an id appears twice, the first record is kept and the later one is rejected with the reason `duplicate id`. A customer whose email is already used is rejected with `duplicate email`.
- **Carts.** A cart is rejected completely if one of its items is bad (unknown product, negative quantity) or its customer does not exist.
- **Calculated fields.** `discounted_price` is the price after the discount percentage. `stock_value` is price x stock. `availability` is "In Stock" if stock is above 0, otherwise "Out of Stock". For cart items, the total is quantity x discounted price (the `total` sent by the source is ignored). Each cart also gets `cart_total` and `total_quantity`.
- **Low stock.** A product is low stock when its stock is below `LOW_STOCK_THRESHOLD` (10).
- **Cart amounts are not sales.** Money in carts is not confirmed revenue, and the analytics endpoint says so.
- **Money** is stored as NUMERIC in PostgreSQL.

## Incremental and full load

The source API sends no "updated at" time, so every saved row gets a `record_hash` (a SHA-256 fingerprint of its values). Comparing hashes tells us if a record changed.

- **Incremental** (default): new records are inserted, changed records are updated, and unchanged records are left alone. The load counts how many rows were inserted, updated and unchanged.
- **Full**: deletes all rows from the four data tables (cart_items, carts, customers, products) and loads everything again, inside one transaction. If anything fails, the old data stays.

An incremental load does not delete rows that disappeared from the source. Use a full load for that.

## Run statuses

| Status | Meaning |
|---|---|
| PENDING | The run was created and has not started yet |
| RUNNING | The run is working |
| SUCCESS | Finished and loaded, no rejected records |
| PARTIAL_SUCCESS | Finished and loaded, but some records were rejected |
| FAILED | Stopped with an error. The saved message has no passwords or customer data |

Only one run can be active at a time. This is enforced by a rule in the database (the `one_active_run` index). A second `POST /pipeline/run` returns 409, and the scheduler skips its turn and logs a warning. A run that stays PENDING or RUNNING for more than 30 minutes (for example after a crash) is marked FAILED when the next run starts, so the pipeline recovers by itself.

## Scheduler

`etl/scheduler.py` uses APScheduler. It runs the pipeline once when it starts and then every `SCHEDULE_INTERVAL_MINUTES` (30). The job allows only one running copy (`max_instances=1`), so runs never overlap. If a scheduled run fails, the scheduler keeps going and tries again at the next time.




## Pipeline API endpoints

Swagger docs: http://127.0.0.1:8000/docs

| Method | Path | What it does |
|---|---|---|
| GET | /health | Checks that the API and the database are up |
| GET | /products | List of products. Optional `category`, `skip` (0), `limit` (10, from 1 to 100) |
| GET | /products/statistics | Totals, average, minimum and maximum price, stock and inventory value, plus a summary per category |
| GET | /products/low-stock | Products with stock below `LOW_STOCK_THRESHOLD` |
| GET | /products/{product_id} | One product |
| GET | /customers | List of customers. Optional `skip`, `limit` |
| GET | /customers/{customer_id} | One customer |
| GET | /customers/{customer_id}/carts | The carts of one customer, with their items |
| GET | /carts | List of carts. Optional `skip`, `limit` |
| GET | /carts/{cart_id} | One cart with its items and `cart_total` |
| POST | /pipeline/run | Starts a run. `load_type` is `incremental` (default) or `full`. Returns 202 and a `run_id` |
| GET | /pipeline/status | The latest run, and whether a run is active now |
| GET | /pipeline/history | List of past runs. Optional `skip`, `limit` |
| GET | /pipeline/history/{run_id} | Details of one run |
| GET | /pipeline/rejected-records | Rejected records with reasons. Optional `run_id`, `entity` (products, customers or carts), `skip`, `limit` |
| GET | /analytics/summary | Number of products, customers and carts, and the total inventory stock value |
| GET | /analytics/top-products-by-price | The 10 most expensive products |
| GET | /analytics/top-products-by-cart-quantity | The 10 products with the highest total quantity in carts |
| GET | /analytics/customer-cart-amounts | Number of carts and total cart amount per customer (cart amounts are not confirmed revenue) |

List endpoints return the `total` number of records and a list of `items`.

Status codes: 200 OK, 202 run accepted, 404 not found, 409 a run is already active, 422 invalid input (for example `skip=-1`, a text id, or a wrong `load_type`), 503 the database cannot be reached.

The SQL behind the analytics, statistics and low-stock endpoints is in `sql/analytics.sql`, so each result can be checked in pgAdmin.

## Limitations

- An incremental load does not delete records that were removed from the source. Use a full load for that.
- Raw files are overwritten when the pipeline runs again on the same day, so only the latest extraction of each day is kept.
- The API has no login. Anyone who can reach port 8000 can start a run.
- The scheduler runs in a PowerShell window. If the window is closed, the scheduling stops.
- On Windows, `Ctrl + C` can be slow to stop the scheduler while it waits for its next run. Closing the terminal window stops it right away.
- A run is started inside the API process. If the API is stopped during a run, that run stays RUNNING until the next run marks it FAILED (after 30 minutes).
- The API returns plain results from SQL queries. The `app/models` and `app/schemas` folders are empty, so Swagger does not show response schemas.
- Cart totals are what customers put in their carts. They are not confirmed sales.




## Diagrams

ETL architecture:

![ETL architecture diagram](docs/architecture_diagram.png)

Database ER diagram:

![ER diagram](docs/er_diagram.png)

## Deliverables

| Deliverable | Where |
|---|---|
| ETL architecture diagram | `docs/architecture_diagram.png` |
| ER diagram | `docs/er_diagram.png` |
| Database schema | `sql/schema.sql` |
| Analytics queries | `sql/analytics.sql` |
| Raw JSON files | `data/raw/<date>/` |
| CSV and Parquet exports | `data/processed/<date>/` |
| Rejected record samples | `data/rejected/<date>/rejected_records.json` and the `rejected_records` table |
| Logs | `logs/pipeline.log` |
| Postman collection | `docs/ecommerce_data_pipeline.postman_collection.json` |
| Screenshots | `docs/screenshots/` (listed below) |
| Pytest report | `pytest_report.txt` |
| Scheduler configuration | `etl/scheduler.py`, interval set by `SCHEDULE_INTERVAL_MINUTES` in `.env` |
| Documentation | This README |

The sample data folders in the repository are dated 2026-12-11 (for example `data/raw/2026-12-11/`). Every run writes into the folder of its own date.

## Screenshots

All screenshots are in `docs/screenshots/`.

| File | Shows |
|---|---|
| `swagger_source_api.png` | Swagger page of the source API |
| `swagger_pipeline_api.png` | Swagger page of the pipeline API |
| `swagger_pipeline_run_history.png` | Response of `GET /pipeline/history` |
| `swagger_pipeline_rejected_records_api.png` | Response of `GET /pipeline/rejected-records` |
| `pgadmin_ecomm_project_tables.png` | The six tables in pgAdmin |
| `DB_pgadmin_status_check.png` | Run statuses in the `pipeline_runs` table |
| `postman_source_products_first_page.png` | Postman: source API products, 200 |
| `health_check_postman.png` | Postman: pipeline API health check, 200 |
| `postman_invalid_limit_check_422.png` | Postman: invalid limit, 422 |
| `pytest_all_testcases_passed.png` | All 77 tests passed |
| `scheduler_running.png` | The scheduler running a pipeline run |