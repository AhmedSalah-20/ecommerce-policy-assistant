-- Olist SQLite schema (README section 6.2 to 6.5).
-- Executed by build_database.py with PRAGMA foreign_keys = ON.
-- Tables are created in dependency order (parents before children).
-- Timestamps are TEXT in ISO-8601 format: YYYY-MM-DD HH:MM:SS (NULL kept as NULL).

CREATE TABLE category_translation (
    product_category_name          TEXT NOT NULL PRIMARY KEY,
    product_category_name_english  TEXT NOT NULL
);

CREATE TABLE customers (
    customer_id              TEXT NOT NULL PRIMARY KEY,   -- one per ORDER
    customer_unique_id       TEXT NOT NULL,               -- one per real PERSON
    customer_zip_code_prefix TEXT,
    customer_city            TEXT,
    customer_state           TEXT
);

CREATE TABLE sellers (
    seller_id              TEXT NOT NULL PRIMARY KEY,
    seller_zip_code_prefix TEXT,
    seller_city            TEXT,
    seller_state           TEXT
);

CREATE TABLE products (
    product_id                  TEXT NOT NULL PRIMARY KEY,
    product_category_name       TEXT,                     -- nullable (610 products have no category)
    product_name_length         INTEGER,                  -- CSV spelling was "lenght"
    product_description_length  INTEGER,                  -- CSV spelling was "lenght"
    product_photos_qty          INTEGER,
    product_weight_g            REAL,
    product_length_cm           REAL,
    product_height_cm           REAL,
    product_width_cm            REAL,
    FOREIGN KEY (product_category_name)
        REFERENCES category_translation (product_category_name)
);

CREATE TABLE orders (
    order_id                       TEXT NOT NULL PRIMARY KEY,
    customer_id                    TEXT NOT NULL,
    order_status                   TEXT NOT NULL,
    order_purchase_timestamp       TEXT,
    order_approved_at              TEXT,
    order_delivered_carrier_date   TEXT,
    order_delivered_customer_date  TEXT,
    order_estimated_delivery_date  TEXT,
    FOREIGN KEY (customer_id) REFERENCES customers (customer_id)
);

CREATE TABLE order_items (
    order_id             TEXT    NOT NULL,
    order_item_id        INTEGER NOT NULL,
    product_id           TEXT    NOT NULL,
    seller_id            TEXT    NOT NULL,
    shipping_limit_date  TEXT,
    price                REAL,
    freight_value        REAL,
    PRIMARY KEY (order_id, order_item_id),
    FOREIGN KEY (order_id)   REFERENCES orders (order_id),
    FOREIGN KEY (product_id) REFERENCES products (product_id),
    FOREIGN KEY (seller_id)  REFERENCES sellers (seller_id)
);

CREATE TABLE order_payments (
    order_id              TEXT    NOT NULL,
    payment_sequential    INTEGER NOT NULL,
    payment_type          TEXT,
    payment_installments  INTEGER,
    payment_value         REAL,
    PRIMARY KEY (order_id, payment_sequential),
    FOREIGN KEY (order_id) REFERENCES orders (order_id)
);

CREATE TABLE order_reviews (
    review_id                TEXT    NOT NULL,
    order_id                 TEXT    NOT NULL,
    review_score             INTEGER,
    review_comment_title     TEXT,
    review_comment_message   TEXT,
    review_creation_date     TEXT,
    review_answer_timestamp  TEXT,
    PRIMARY KEY (review_id, order_id),                    -- composite key (README 6.3)
    FOREIGN KEY (order_id) REFERENCES orders (order_id)
);

-- Indexes (README 6.5). Primary keys are indexed automatically.
CREATE INDEX idx_orders_customer_id        ON orders (customer_id);
CREATE INDEX idx_orders_status             ON orders (order_status);
CREATE INDEX idx_orders_purchase_ts        ON orders (order_purchase_timestamp);
CREATE INDEX idx_order_items_product_id    ON order_items (product_id);
CREATE INDEX idx_order_items_seller_id     ON order_items (seller_id);
CREATE INDEX idx_order_payments_type       ON order_payments (payment_type);
CREATE INDEX idx_order_reviews_order_id    ON order_reviews (order_id);
CREATE INDEX idx_products_category         ON products (product_category_name);
CREATE INDEX idx_customers_unique_id       ON customers (customer_unique_id);
CREATE INDEX idx_customers_state           ON customers (customer_state);
CREATE INDEX idx_sellers_state             ON sellers (seller_state);