CREATE TABLE IF NOT EXISTS products (
    product_id          INTEGER PRIMARY KEY,
    name                VARCHAR(200) NOT NULL,
    category            VARCHAR(100) NOT NULL,
    brand               VARCHAR(100) NOT NULL,
    price               NUMERIC(12, 2) NOT NULL CHECK (price >= 0),
    discount_percentage NUMERIC(5, 2) NOT NULL DEFAULT 0
                        CHECK (discount_percentage BETWEEN 0 AND 100),
    rating              NUMERIC(3, 1) CHECK (rating BETWEEN 0 AND 5),
    stock               INTEGER NOT NULL CHECK (stock >= 0),
    discounted_price    NUMERIC(12, 2) NOT NULL,
    stock_value         NUMERIC(14, 2) NOT NULL,
    availability        VARCHAR(20) NOT NULL,
    record_hash         VARCHAR(64) NOT NULL,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_products_category ON products (category);

CREATE INDEX IF NOT EXISTS idx_products_stock ON products (stock);

CREATE TABLE IF NOT EXISTS customers (
    customer_id  INTEGER PRIMARY KEY,
    first_name   VARCHAR(100) NOT NULL,
    last_name    VARCHAR(100) NOT NULL,
    full_name    VARCHAR(200) NOT NULL,
    email        VARCHAR(255) NOT NULL UNIQUE,
    phone        VARCHAR(30),
    city         VARCHAR(100),
    state        VARCHAR(100),
    country      VARCHAR(100),
    record_hash  VARCHAR(64) NOT NULL,
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS carts (
    cart_id         INTEGER PRIMARY KEY,
    customer_id     INTEGER NOT NULL REFERENCES customers (customer_id),
    total_quantity  INTEGER NOT NULL CHECK (total_quantity >= 0),
    cart_total      NUMERIC(14, 2) NOT NULL CHECK (cart_total >= 0),
    record_hash     VARCHAR(64) NOT NULL,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_carts_customer ON carts (customer_id);

CREATE TABLE IF NOT EXISTS cart_items (
    cart_id           INTEGER NOT NULL REFERENCES carts (cart_id) ON DELETE CASCADE,
    product_id        INTEGER NOT NULL REFERENCES products (product_id),
    customer_id       INTEGER NOT NULL REFERENCES customers (customer_id),
    quantity          INTEGER NOT NULL CHECK (quantity >= 0),
    price             NUMERIC(12, 2) NOT NULL CHECK (price >= 0),
    discounted_price  NUMERIC(12, 2) NOT NULL,
    total             NUMERIC(14, 2) NOT NULL,
    record_hash       VARCHAR(64) NOT NULL,
    created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (cart_id, product_id)
);

CREATE INDEX IF NOT EXISTS idx_cart_items_product ON cart_items (product_id);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id            SERIAL PRIMARY KEY,
    status            VARCHAR(20) NOT NULL
                      CHECK (status IN ('PENDING', 'RUNNING', 'SUCCESS', 'FAILED', 'PARTIAL_SUCCESS')),
    load_type         VARCHAR(20) NOT NULL CHECK (load_type IN ('FULL', 'INCREMENTAL')),
    source            VARCHAR(255) NOT NULL,
    started_at        TIMESTAMP,
    ended_at          TIMESTAMP,
    duration_seconds  NUMERIC(10, 2),
    extracted_count   INTEGER NOT NULL DEFAULT 0,
    valid_count       INTEGER NOT NULL DEFAULT 0,
    rejected_count    INTEGER NOT NULL DEFAULT 0,
    inserted_count    INTEGER NOT NULL DEFAULT 0,
    updated_count     INTEGER NOT NULL DEFAULT 0,
    unchanged_count   INTEGER NOT NULL DEFAULT 0,
    error_message     TEXT,
    created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS one_active_run ON pipeline_runs ((1))
    WHERE status IN ('PENDING', 'RUNNING');

CREATE TABLE IF NOT EXISTS rejected_records (
    rejected_id  SERIAL PRIMARY KEY,
    run_id       INTEGER NOT NULL REFERENCES pipeline_runs (run_id),
    entity       VARCHAR(30) NOT NULL,
    record_id    VARCHAR(50),
    reason       VARCHAR(255) NOT NULL,
    raw_record   JSONB,
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_rejected_run ON rejected_records (run_id);


ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS raw_folder VARCHAR(255);

ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS processed_folder VARCHAR(255);

ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS rejected_folder VARCHAR(255);

ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS heartbeat_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;

ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS load_committed_at TIMESTAMP;

ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS deleted_count INTEGER NOT NULL DEFAULT 0;