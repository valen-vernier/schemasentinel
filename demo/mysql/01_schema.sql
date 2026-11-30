-- SchemaSentinel demo dataset for MySQL 8.0.
-- All generated values are derived from deterministic CRC32 hashes of a row number; no RAND() is used.
-- The dataset deliberately contains data-quality and schema-design defects described in ../README.md.

CREATE DATABASE IF NOT EXISTS `demo`
    CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE `demo`;

-- demo_ro is the read-only user used by SchemaSentinel scan demos. It can select
-- demo tables and read-only digest counters, and has no write, CREATE, DROP or GRANT privileges.
CREATE USER IF NOT EXISTS 'demo_ro'@'%' IDENTIFIED BY 'demo_ro';
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'demo_ro'@'%';
GRANT SELECT ON `demo`.* TO 'demo_ro'@'%';
GRANT SELECT ON `performance_schema`.setup_consumers TO 'demo_ro'@'%';
GRANT SELECT ON `performance_schema`.events_statements_summary_by_digest TO 'demo_ro'@'%';

-- Recursive CTEs below generate up to 36000 rows; the default depth of 1000 is too low.
SET SESSION cte_max_recursion_depth = 100000;

-- Re-runnable: drop in reverse dependency order before recreating everything.
SET SESSION FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS `legacy_notes_dump`;
DROP TABLE IF EXISTS `UsrAccount`;
DROP TABLE IF EXISTS `audit_events`;
DROP TABLE IF EXISTS `reviews`;
DROP TABLE IF EXISTS `returns`;
DROP TABLE IF EXISTS `shipments`;
DROP TABLE IF EXISTS `invoices`;
DROP TABLE IF EXISTS `payments`;
DROP TABLE IF EXISTS `order_items`;
DROP TABLE IF EXISTS `orders`;
DROP TABLE IF EXISTS `promotions`;
DROP TABLE IF EXISTS `coupons`;
DROP TABLE IF EXISTS `wishlists`;
DROP TABLE IF EXISTS `cart_items`;
DROP TABLE IF EXISTS `carts`;
DROP TABLE IF EXISTS `addresses`;
DROP TABLE IF EXISTS `customers`;
DROP TABLE IF EXISTS `inventory`;
DROP TABLE IF EXISTS `products`;
DROP TABLE IF EXISTS `warehouses`;
DROP TABLE IF EXISTS `suppliers`;
DROP TABLE IF EXISTS `brands`;
DROP TABLE IF EXISTS `categories`;
DROP TABLE IF EXISTS `settings`;
DROP TABLE IF EXISTS `exchange_rates`;
DROP TABLE IF EXISTS `currencies`;
DROP TABLE IF EXISTS `employees`;
DROP TABLE IF EXISTS `departments`;

CREATE TABLE IF NOT EXISTS departments (
    department_id      SMALLINT AUTO_INCREMENT PRIMARY KEY,
    name               VARCHAR(80) NOT NULL,
    cost_center        VARCHAR(20) NOT NULL,
    budget_amount      DECIMAL(14,2) NOT NULL,
    created_at         DATETIME NOT NULL,
    updated_at         DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS employees (
    employee_id        INT AUTO_INCREMENT PRIMARY KEY,
    department_id      SMALLINT NOT NULL,
    first_name         VARCHAR(60) NOT NULL,
    last_name          VARCHAR(60) NOT NULL,
    email              VARCHAR(160) NOT NULL,
    dni_text           VARCHAR(20) NOT NULL,
    age                SMALLINT NOT NULL,
    salary_amount      DECIMAL(14,2) NOT NULL,
    hire_date_text     VARCHAR(10) NOT NULL,
    status_txt         VARCHAR(20) NOT NULL,
    created_at         DATETIME NOT NULL,
    updated_at         DATETIME NOT NULL,
    CONSTRAINT fk_employees_department FOREIGN KEY (department_id) REFERENCES departments (department_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS currencies (
    currency_code      CHAR(3) NOT NULL PRIMARY KEY,
    currency_name      VARCHAR(80) NOT NULL,
    symbol             VARCHAR(10) NOT NULL,
    is_active          BOOLEAN NOT NULL,
    created_at         DATETIME NOT NULL,
    updated_at         DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS exchange_rates (
    exchange_rate_id   BIGINT AUTO_INCREMENT PRIMARY KEY,
    currency_code      CHAR(3) NOT NULL,
    rate_date          DATE NOT NULL,
    rate_to_usd        DECIMAL(18,8) NOT NULL,
    source_system      VARCHAR(40) NOT NULL,
    created_at         DATETIME NOT NULL,
    updated_at         DATETIME NOT NULL,
    KEY idx_exchange_rates_date (rate_date),
    CONSTRAINT fk_exchange_rates_currency FOREIGN KEY (currency_code) REFERENCES currencies (currency_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Intentionally missing created_at and updated_at; setting_value is always 'enabled'.
CREATE TABLE IF NOT EXISTS settings (
    setting_key        VARCHAR(80) NOT NULL PRIMARY KEY,
    setting_value      VARCHAR(255) NOT NULL,
    description        VARCHAR(255) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS categories (
    category_id        INT AUTO_INCREMENT PRIMARY KEY,
    parent_category_id INT NULL,
    category_name      VARCHAR(100) NOT NULL,
    slug               VARCHAR(120) NOT NULL,
    created_at         DATETIME NOT NULL,
    updated_at         DATETIME NOT NULL,
    CONSTRAINT fk_categories_parent FOREIGN KEY (parent_category_id) REFERENCES categories (category_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS brands (
    brand_id           INT AUTO_INCREMENT PRIMARY KEY,
    brand_name         VARCHAR(100) NOT NULL,
    country_code       VARCHAR(2) NOT NULL,
    website_url        VARCHAR(255) NOT NULL,
    created_at         DATETIME NOT NULL,
    updated_at         DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id        INT AUTO_INCREMENT PRIMARY KEY,
    legal_name         VARCHAR(140) NOT NULL,
    cuit_text          VARCHAR(20) NOT NULL,
    contact_email      VARCHAR(160) NOT NULL,
    phone_number       VARCHAR(40) NOT NULL,
    country_code       VARCHAR(2) NOT NULL,
    created_at         DATETIME NOT NULL,
    updated_at         DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS warehouses (
    warehouse_id       INT AUTO_INCREMENT PRIMARY KEY,
    warehouse_code     VARCHAR(20) NOT NULL,
    warehouse_name     VARCHAR(100) NOT NULL,
    city               VARCHAR(80) NOT NULL,
    country_code       VARCHAR(2) NOT NULL,
    capacity_units     INT NOT NULL,
    created_at         DATETIME NOT NULL,
    updated_at         DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Wide table (38 columns) with a CSV-in-column tags field, DOUBLE money and redundant name indexes.
CREATE TABLE IF NOT EXISTS products (
    product_id              INT AUTO_INCREMENT PRIMARY KEY,
    sku                     VARCHAR(40) NOT NULL,
    name                    VARCHAR(120) NOT NULL,
    slug                    VARCHAR(140) NOT NULL,
    short_description       TEXT NULL,
    long_description        TEXT NOT NULL,
    category_id             INT NOT NULL,
    brand_id                INT NOT NULL,
    supplier_id             INT NOT NULL,
    base_currency_code      CHAR(3) NOT NULL,
    cost_double             DOUBLE NOT NULL,
    list_price_double       DOUBLE NOT NULL,
    sale_price              DECIMAL(12,2) NULL,
    tax_rate                DECIMAL(6,4) NOT NULL,
    weight_kg               DECIMAL(10,3) NOT NULL,
    length_cm               DECIMAL(10,2) NOT NULL,
    width_cm                DECIMAL(10,2) NOT NULL,
    height_cm               DECIMAL(10,2) NOT NULL,
    color                   VARCHAR(30) NOT NULL,
    size_label              VARCHAR(20) NOT NULL,
    material                VARCHAR(60) NOT NULL,
    tags                    VARCHAR(500) NOT NULL,
    barcode                 VARCHAR(32) NOT NULL,
    is_active               BOOLEAN NOT NULL,
    is_featured             BOOLEAN NOT NULL,
    stock_alert_threshold   INT NOT NULL,
    reorder_lead_days       INT NOT NULL,
    min_order_qty           INT NOT NULL,
    max_order_qty           INT NOT NULL,
    warranty_months         INT NOT NULL,
    image_url               VARCHAR(255) NOT NULL,
    manual_url              VARCHAR(255) NOT NULL,
    meta_title              VARCHAR(160) NOT NULL,
    meta_description        VARCHAR(300) NOT NULL,
    rating_avg              DECIMAL(3,2) NOT NULL,
    rating_count            INT NOT NULL,
    created_at              DATETIME NOT NULL,
    updated_at              DATETIME NOT NULL,
    UNIQUE KEY uq_products_sku (sku),
    KEY idx_products_category_id (category_id),
    KEY idx_products_name (name),
    KEY idx_products_name_category (name, category_id),
    CONSTRAINT fk_products_category FOREIGN KEY (category_id) REFERENCES categories (category_id),
    CONSTRAINT fk_products_brand FOREIGN KEY (brand_id) REFERENCES brands (brand_id),
    CONSTRAINT fk_products_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers (supplier_id),
    CONSTRAINT fk_products_currency FOREIGN KEY (base_currency_code) REFERENCES currencies (currency_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- No timestamps; warehouse_id is an unenforced logical FK containing orphan values.
CREATE TABLE IF NOT EXISTS inventory (
    inventory_id           BIGINT AUTO_INCREMENT PRIMARY KEY,
    product_id             INT NOT NULL,
    warehouse_id           INT NOT NULL,
    quantity_on_hand       INT NOT NULL,
    quantity_reserved      INT NOT NULL,
    reorder_point          INT NOT NULL,
    last_count_date        DATE NOT NULL,
    KEY idx_inventory_product_id (product_id),
    CONSTRAINT fk_inventory_product FOREIGN KEY (product_id) REFERENCES products (product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- phone1/phone2/phone3 are repeating groups; dates and identifiers are stored as text.
-- middle_name is nullable but populated in every row; emails and CUITs contain defects.
CREATE TABLE IF NOT EXISTS customers (
    customer_id            INT AUTO_INCREMENT PRIMARY KEY,
    first_name             VARCHAR(60) NOT NULL,
    last_name              VARCHAR(60) NOT NULL,
    middle_name            VARCHAR(40) NULL,
    email                  VARCHAR(160) NOT NULL,
    dni_text               VARCHAR(20) NOT NULL,
    cuit_text              VARCHAR(20) NOT NULL,
    phone1                 VARCHAR(40) NOT NULL,
    phone2                 VARCHAR(40) NOT NULL,
    phone3                 VARCHAR(40) NOT NULL,
    status_txt             VARCHAR(20) NOT NULL,
    country_code           VARCHAR(2) NOT NULL,
    birth_date_text        VARCHAR(10) NOT NULL,
    age                    SMALLINT NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    KEY idx_customers_email (email),
    KEY idx_customers_email_created (email, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS addresses (
    address_id             BIGINT AUTO_INCREMENT PRIMARY KEY,
    customer_id            INT NOT NULL,
    address_type           VARCHAR(20) NOT NULL,
    line1                  VARCHAR(160) NOT NULL,
    line2                  VARCHAR(160) NULL,
    city                   VARCHAR(80) NOT NULL,
    province               VARCHAR(80) NOT NULL,
    postal_code            VARCHAR(12) NOT NULL,
    country_code           VARCHAR(2) NOT NULL,
    is_default             BOOLEAN NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    KEY idx_addresses_customer_id (customer_id),
    CONSTRAINT fk_addresses_customer FOREIGN KEY (customer_id) REFERENCES customers (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS carts (
    cart_id                INT AUTO_INCREMENT PRIMARY KEY,
    customer_id            INT NOT NULL,
    status_txt             VARCHAR(20) NOT NULL,
    currency_code          CHAR(3) NOT NULL,
    expires_at             DATETIME NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    KEY idx_carts_customer_id (customer_id),
    CONSTRAINT fk_carts_customer FOREIGN KEY (customer_id) REFERENCES customers (customer_id),
    CONSTRAINT fk_carts_currency FOREIGN KEY (currency_code) REFERENCES currencies (currency_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- cart_id has an InnoDB-generated FK index; product_id has an explicit index.
CREATE TABLE IF NOT EXISTS cart_items (
    cart_item_id           BIGINT AUTO_INCREMENT PRIMARY KEY,
    cart_id                INT NOT NULL,
    product_id             INT NOT NULL,
    quantity               INT NOT NULL,
    unit_price             DECIMAL(12,2) NOT NULL,
    added_at               DATETIME NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    KEY idx_cart_items_product_id (product_id),
    CONSTRAINT fk_cart_items_cart FOREIGN KEY (cart_id) REFERENCES carts (cart_id),
    CONSTRAINT fk_cart_items_product FOREIGN KEY (product_id) REFERENCES products (product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS wishlists (
    wishlist_id            INT AUTO_INCREMENT PRIMARY KEY,
    customer_id            INT NOT NULL,
    wishlist_name          VARCHAR(100) NOT NULL,
    is_public              BOOLEAN NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    KEY idx_wishlists_customer_id (customer_id),
    CONSTRAINT fk_wishlists_customer FOREIGN KEY (customer_id) REFERENCES customers (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS coupons (
    coupon_code            VARCHAR(30) NOT NULL PRIMARY KEY,
    discount_type          VARCHAR(10) NOT NULL,
    discount_value         DECIMAL(10,2) NOT NULL,
    max_uses               INT NOT NULL,
    used_count             INT NOT NULL,
    valid_from             DATE NOT NULL,
    valid_to               DATE NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS promotions (
    promotion_id           INT AUTO_INCREMENT PRIMARY KEY,
    promotion_name         VARCHAR(120) NOT NULL,
    description            VARCHAR(300) NOT NULL,
    discount_percent       DECIMAL(5,2) NOT NULL,
    starts_at              DATETIME NOT NULL,
    ends_at                DATETIME NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- order_date_text is a VARCHAR date; redundant customer_id indexes are defined below.
CREATE TABLE IF NOT EXISTS orders (
    order_id               BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_number           VARCHAR(30) NOT NULL,
    customer_id            INT NOT NULL,
    currency_code          CHAR(3) NOT NULL,
    status_txt             VARCHAR(20) NOT NULL,
    order_date_text        VARCHAR(10) NOT NULL,
    total_amount           DECIMAL(14,2) NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    UNIQUE KEY uq_orders_order_number (order_number),
    KEY idx_orders_customer_id (customer_id),
    KEY idx_orders_customer_status (customer_id, status_txt),
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers (customer_id),
    CONSTRAINT fk_orders_currency FOREIGN KEY (currency_code) REFERENCES currencies (currency_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- InnoDB creates an index for order_id; in PostgreSQL this FK is intentionally unindexed.
CREATE TABLE IF NOT EXISTS order_items (
    order_item_id          BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id               BIGINT NOT NULL,
    product_id             INT NOT NULL,
    quantity               INT NOT NULL,
    unit_price             DECIMAL(12,2) NOT NULL,
    discount_amount        DECIMAL(12,2) NOT NULL,
    line_total             DECIMAL(14,2) NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    KEY idx_order_items_product_id (product_id),
    CONSTRAINT fk_order_items_order FOREIGN KEY (order_id) REFERENCES orders (order_id),
    CONSTRAINT fk_order_items_product FOREIGN KEY (product_id) REFERENCES products (product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- amount_float is money stored as a DOUBLE.
CREATE TABLE IF NOT EXISTS payments (
    payment_id             BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id               BIGINT NOT NULL,
    payment_method         VARCHAR(30) NOT NULL,
    amount_float           DOUBLE NOT NULL,
    currency_code          CHAR(3) NOT NULL,
    paid_at                DATETIME NOT NULL,
    status_txt             VARCHAR(20) NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    KEY idx_payments_order_status (order_id, status_txt),
    CONSTRAINT fk_payments_order FOREIGN KEY (order_id) REFERENCES orders (order_id),
    CONSTRAINT fk_payments_currency FOREIGN KEY (currency_code) REFERENCES currencies (currency_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id             BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id               BIGINT NOT NULL,
    invoice_number         VARCHAR(30) NOT NULL,
    issued_date            DATE NOT NULL,
    due_date               DATE NOT NULL,
    total_amount           DECIMAL(14,2) NOT NULL,
    status_txt             VARCHAR(20) NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    UNIQUE KEY uq_invoices_invoice_number (invoice_number),
    CONSTRAINT fk_invoices_order FOREIGN KEY (order_id) REFERENCES orders (order_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- order_id is a logical, unenforced and unindexed relationship containing orphans.
CREATE TABLE IF NOT EXISTS shipments (
    shipment_id            BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id               BIGINT NOT NULL,
    carrier                VARCHAR(50) NOT NULL,
    tracking_number        VARCHAR(60) NOT NULL,
    shipped_date           DATE NOT NULL,
    delivered_date         DATE NULL,
    status_txt             VARCHAR(20) NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- order_id is a logical, unenforced and unindexed relationship containing orphans.
CREATE TABLE IF NOT EXISTS returns (
    return_id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id               BIGINT NOT NULL,
    product_id             INT NOT NULL,
    quantity               INT NOT NULL,
    reason_code            VARCHAR(30) NOT NULL,
    status_txt             VARCHAR(20) NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    KEY idx_returns_product_id (product_id),
    CONSTRAINT fk_returns_product FOREIGN KEY (product_id) REFERENCES products (product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- rating contains out-of-range values; customer_id is unindexed in PostgreSQL.
CREATE TABLE IF NOT EXISTS reviews (
    review_id              BIGINT AUTO_INCREMENT PRIMARY KEY,
    product_id             INT NOT NULL,
    customer_id            INT NOT NULL,
    rating                 SMALLINT NOT NULL,
    title                  VARCHAR(120) NOT NULL,
    body                   TEXT NOT NULL,
    is_verified            BOOLEAN NOT NULL,
    created_at             DATETIME NOT NULL,
    updated_at             DATETIME NOT NULL,
    KEY idx_reviews_product_id (product_id),
    CONSTRAINT fk_reviews_product FOREIGN KEY (product_id) REFERENCES products (product_id),
    CONSTRAINT fk_reviews_customer FOREIGN KEY (customer_id) REFERENCES customers (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- No primary key, no relationships and a single low-cardinality action value.
CREATE TABLE IF NOT EXISTS audit_events (
    event_time             DATETIME NOT NULL,
    actor                  VARCHAR(80) NOT NULL,
    action                 VARCHAR(40) NOT NULL,
    entity_name            VARCHAR(60) NOT NULL,
    entity_id              BIGINT NOT NULL,
    details                TEXT NOT NULL,
    created_at             DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Inconsistent mixed-case table and column names; CamelCase timestamps only.
CREATE TABLE IF NOT EXISTS `UsrAccount` (
    `UsrID`                INT NOT NULL PRIMARY KEY,
    `LoginName`            VARCHAR(80) NOT NULL,
    `EmailAddress`         VARCHAR(160) NOT NULL,
    `IsActive`             BOOLEAN NOT NULL,
    `PasswordHash`         VARCHAR(255) NOT NULL,
    `CreatedAt`            DATETIME NOT NULL,
    `UpdatedAt`            DATETIME NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Junk table: no primary key, no relationships, no conventional timestamps.
CREATE TABLE IF NOT EXISTS legacy_notes_dump (
    note_text              TEXT NOT NULL,
    source_file            VARCHAR(120) NOT NULL,
    imported_at            VARCHAR(30) NOT NULL,
    raw_line               INT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Dimensions and configuration -------------------------------------------------

INSERT INTO departments (department_id, name, cost_center, budget_amount, created_at, updated_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 12
)
SELECT n,
       CONCAT('Department ', n),
       CONCAT('CC-', LPAD(n, 4, '0')),
       100000 + MOD(CRC32(CONCAT('dept:', n)), 900000),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 30) HOUR),
       DATE_ADD('2025-02-01 00:00:00', INTERVAL MOD(n, 30) HOUR)
FROM seq;

INSERT INTO employees (
    employee_id, department_id, first_name, last_name, email, dni_text, age,
    salary_amount, hire_date_text, status_txt, created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 400
), h AS (
    SELECT n,
           CRC32(CONCAT('emp-a:', n)) AS h1,
           CRC32(CONCAT('emp-b:', n)) AS h2
    FROM seq
)
SELECT n,
       1 + MOD(h1, 12),
       CONCAT('First', n),
       CONCAT('Last', n),
       CASE WHEN MOD(n, 401) = 0 THEN 'bad-employee-email' ELSE CONCAT('employee', n, '@example.com') END,
       CASE WHEN MOD(n, 97) = 0 THEN CONCAT('DNI-', n) ELSE LPAD(10000000 + MOD(h2, 89999999), 8, '0') END,
       CASE WHEN MOD(n, 211) = 0 THEN 250 WHEN MOD(n, 307) = 0 THEN -4 ELSE 22 + MOD(h1, 42) END,
       CASE WHEN MOD(n, 173) = 0 THEN 99999999.99 ELSE 45000 + MOD(h2, 90000) END,
       DATE_FORMAT(DATE_ADD('2018-01-01', INTERVAL MOD(n, 2400) DAY), '%Y-%m-%d'),
       'ACTIVE',
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 100) HOUR),
       DATE_ADD('2025-03-01 00:00:00', INTERVAL MOD(n, 100) HOUR)
FROM h;

INSERT INTO currencies (currency_code, currency_name, symbol, is_active, created_at, updated_at) VALUES
    ('USD', 'US Dollar', '$', 1, '2025-01-01 00:00:00', '2025-01-02 00:00:00'),
    ('EUR', 'Euro', 'EUR', 1, '2025-01-01 00:00:00', '2025-01-02 00:00:00'),
    ('GBP', 'Pound Sterling', 'GBP', 1, '2025-01-01 00:00:00', '2025-01-02 00:00:00'),
    ('ARS', 'Argentine Peso', 'ARS', 1, '2025-01-01 00:00:00', '2025-01-02 00:00:00'),
    ('BRL', 'Brazilian Real', 'BRL', 1, '2025-01-01 00:00:00', '2025-01-02 00:00:00'),
    ('CLP', 'Chilean Peso', 'CLP', 1, '2025-01-01 00:00:00', '2025-01-02 00:00:00'),
    ('UYU', 'Uruguayan Peso', 'UYU', 1, '2025-01-01 00:00:00', '2025-01-02 00:00:00'),
    ('CNY', 'Chinese Yuan', 'CNY', 0, '2025-01-01 00:00:00', '2025-01-02 00:00:00');

INSERT INTO exchange_rates (
    exchange_rate_id, currency_code, rate_date, rate_to_usd, source_system, created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 240
), h AS (
    SELECT n, CRC32(CONCAT('fx:', n)) AS h1 FROM seq
)
SELECT n,
       ELT(MOD(h1, 8) + 1, 'USD', 'EUR', 'GBP', 'UYU', 'ARS', 'BRL', 'CLP', 'CNY'),
       DATE_ADD('2025-01-01', INTERVAL MOD(n, 240) DAY),
       CASE WHEN MOD(n, 8) = 1 THEN 1 ELSE 0.05 + MOD(h1, 90000) / 10000 END,
       'manual-feed',
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 240) HOUR),
       DATE_ADD('2025-04-01 00:00:00', INTERVAL MOD(n, 240) HOUR)
FROM h;

INSERT INTO settings (setting_key, setting_value, description)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 30
)
SELECT CONCAT('feature.flag.', LPAD(n, 3, '0')),
       'enabled',
       CONCAT('Demo setting ', n)
FROM seq;

INSERT INTO categories (category_id, parent_category_id, category_name, slug, created_at, updated_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 40
), h AS (
    SELECT n, CRC32(CONCAT('cat:', n)) AS h1 FROM seq
)
SELECT n,
       CASE WHEN n <= 4 THEN NULL ELSE 1 + MOD(h1, n - 1) END,
       CONCAT('Category ', n),
       CONCAT('category-', n),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 40) HOUR),
       DATE_ADD('2025-02-01 00:00:00', INTERVAL MOD(n, 40) HOUR)
FROM h;

INSERT INTO brands (brand_id, brand_name, country_code, website_url, created_at, updated_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 60
), h AS (
    SELECT n, CRC32(CONCAT('brand:', n)) AS h1 FROM seq
)
SELECT n,
       CONCAT('Brand ', n),
       ELT(MOD(h1, 5) + 1, 'AR', 'BR', 'US', 'CL', 'UY'),
       CONCAT('https://brand-', n, '.example.com'),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 60) HOUR),
       DATE_ADD('2025-02-01 00:00:00', INTERVAL MOD(n, 60) HOUR)
FROM h;

INSERT INTO suppliers (supplier_id, legal_name, cuit_text, contact_email, phone_number, country_code, created_at, updated_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 80
), h AS (
    SELECT n, CRC32(CONCAT('supplier:', n)) AS h1 FROM seq
)
SELECT n,
       CONCAT('Supplier Legal Name ', n),
       CASE WHEN MOD(n, 29) = 0 THEN '30-61161570-9' ELSE '30-61161570-8' END,
       CASE WHEN MOD(n, 31) = 0 THEN 'not-an-email' ELSE CONCAT('supplier', n, '@example.com') END,
       CONCAT('+54 11 4', LPAD(MOD(h1, 10000000), 7, '0')),
       ELT(MOD(h1, 5) + 1, 'AR', 'BR', 'US', 'CL', 'UY'),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 80) HOUR),
       DATE_ADD('2025-02-01 00:00:00', INTERVAL MOD(n, 80) HOUR)
FROM h;

INSERT INTO warehouses (warehouse_id, warehouse_code, warehouse_name, city, country_code, capacity_units, created_at, updated_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 20
), h AS (
    SELECT n, CRC32(CONCAT('wh:', n)) AS h1 FROM seq
)
SELECT n,
       CONCAT('WH-', LPAD(n, 3, '0')),
       CONCAT('Warehouse ', n),
       ELT(MOD(h1, 5) + 1, 'Buenos Aires', 'Sao Paulo', 'Santiago', 'Montevideo', 'Miami'),
       ELT(MOD(h1, 5) + 1, 'AR', 'BR', 'CL', 'UY', 'US'),
       10000 + MOD(h1, 90000),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 20) HOUR),
       DATE_ADD('2025-02-01 00:00:00', INTERVAL MOD(n, 20) HOUR)
FROM h;

-- Catalog ----------------------------------------------------------------------

INSERT INTO products (
    product_id, sku, name, slug, short_description, long_description,
    category_id, brand_id, supplier_id, base_currency_code,
    cost_double, list_price_double, sale_price, tax_rate,
    weight_kg, length_cm, width_cm, height_cm,
    color, size_label, material, tags, barcode,
    is_active, is_featured, stock_alert_threshold, reorder_lead_days,
    min_order_qty, max_order_qty, warranty_months,
    image_url, manual_url, meta_title, meta_description,
    rating_avg, rating_count, created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 4000
), h AS (
    SELECT n,
           CRC32(CONCAT('prod-a:', n)) AS h1,
           CRC32(CONCAT('prod-b:', n)) AS h2,
           CRC32(CONCAT('prod-c:', n)) AS h3
    FROM seq
)
SELECT n,
       CONCAT('SKU-', LPAD(n, 8, '0')),
       CONCAT('Product ', n),
       CONCAT('product-', LPAD(n, 8, '0')),
       CONCAT('Short description for product ', n),
       CONCAT('Long description for product ', n, ' with synthetic catalog text.'),
       1 + MOD(h1, 40),
       1 + MOD(h2, 60),
       1 + MOD(h3, 80),
       ELT(MOD(h1, 4) + 1, 'USD', 'EUR', 'GBP', 'ARS'),
       CASE WHEN MOD(n, 251) = 0 THEN -5.50 ELSE ROUND(4.99 + MOD(h2, 200000) / 100, 2) END,
       CASE WHEN MOD(n, 197) = 0 THEN -12.34 WHEN MOD(n, 223) = 0 THEN 0
            ELSE ROUND(9.99 + MOD(h1, 500000) / 100, 2) END,
       CASE WHEN MOD(n, 17) = 0 THEN NULL ELSE ROUND(19.99 + MOD(h1, 300000) / 100, 2) END,
       ROUND(0.105 + MOD(h2, 200) / 10000, 4),
       ROUND(0.100 + MOD(h1, 5000) / 1000, 3),
       ROUND(5 + MOD(h1, 200) / 10, 2),
       ROUND(3 + MOD(h2, 200) / 10, 2),
       ROUND(2 + MOD(h3, 200) / 10, 2),
       CASE WHEN MOD(n, 97) = 0 THEN 'Unspecified' ELSE 'Black' END,
       ELT(MOD(h1, 5) + 1, 'XS', 'S', 'M', 'L', 'XL'),
       ELT(MOD(h2, 4) + 1, 'Cotton', 'Steel', 'Plastic', 'Wood'),
       CASE WHEN MOD(n, 3) = 0 THEN 'electronics,featured'
            WHEN MOD(n, 3) = 1 THEN 'home,clearance,sale'
            ELSE 'accessories,new' END,
       CONCAT('BC-', LPAD(n, 12, '0')),
       CASE WHEN MOD(n, 29) = 0 THEN 0 ELSE 1 END,
       CASE WHEN MOD(n, 37) = 0 THEN 1 ELSE 0 END,
       5 + MOD(h1, 95),
       1 + MOD(h2, 45),
       1 + MOD(h1, 10),
       10 + MOD(h2, 90),
       1 + MOD(h3, 36),
       CONCAT('/images/product-', n, '.jpg'),
       CONCAT('/manuals/product-', n, '.pdf'),
       CONCAT('Buy Product ', n, ' | Demo Store'),
       CONCAT('Demo store product description for item ', n),
       ROUND(1 + MOD(h3, 400) / 100, 2),
       MOD(h3, 5000),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO inventory (inventory_id, product_id, warehouse_id, quantity_on_hand, quantity_reserved, reorder_point, last_count_date)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 8000
), h AS (
    SELECT n,
           CRC32(CONCAT('inv-a:', n)) AS h1,
           CRC32(CONCAT('inv-b:', n)) AS h2
    FROM seq
)
SELECT n,
       1 + MOD(n - 1, 4000),
       CASE WHEN MOD(n, 631) = 0 THEN 9999 ELSE 1 + MOD(h1, 20) END,
       CASE WHEN MOD(n, 419) = 0 THEN -50 ELSE MOD(h2, 5000) END,
       MOD(h1, 200),
       MOD(h2, 100),
       DATE_ADD('2025-01-01', INTERVAL MOD(n, 300) DAY)
FROM h;

-- Customers: deterministic modulo-11 CUIT check digits, with bad-checksum rows.
INSERT INTO customers (
    customer_id, first_name, last_name, middle_name, email, dni_text, cuit_text,
    phone1, phone2, phone3, status_txt, country_code, birth_date_text, age,
    created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 5000
), h AS (
    SELECT n,
           CRC32(CONCAT('cust-a:', n)) AS h1,
           CRC32(CONCAT('cust-b:', n)) AS h2,
           CRC32(CONCAT('cust-c:', n)) AS h3
    FROM seq
), cuit_base AS (
    SELECT n,
           ELT(MOD(h1, 5) + 1, 20, 23, 27, 30, 33) AS pref,
           LPAD(10000000 + MOD(h2, 89999999), 8, '0') AS body
    FROM h
), cuit_digits AS (
    SELECT n, pref, body,
           CAST(SUBSTRING(pref, 1, 1) AS UNSIGNED) AS d1,
           CAST(SUBSTRING(pref, 2, 1) AS UNSIGNED) AS d2,
           CAST(SUBSTRING(body, 1, 1) AS UNSIGNED) AS d3,
           CAST(SUBSTRING(body, 2, 1) AS UNSIGNED) AS d4,
           CAST(SUBSTRING(body, 3, 1) AS UNSIGNED) AS d5,
           CAST(SUBSTRING(body, 4, 1) AS UNSIGNED) AS d6,
           CAST(SUBSTRING(body, 5, 1) AS UNSIGNED) AS d7,
           CAST(SUBSTRING(body, 6, 1) AS UNSIGNED) AS d8,
           CAST(SUBSTRING(body, 7, 1) AS UNSIGNED) AS d9,
           CAST(SUBSTRING(body, 8, 1) AS UNSIGNED) AS d10
    FROM cuit_base
), cuit_check AS (
    SELECT n, pref, body,
           11 - MOD(d1 * 5 + d2 * 4 + d3 * 3 + d4 * 2 + d5 * 7 +
                    d6 * 6 + d7 * 5 + d8 * 4 + d9 * 3 + d10 * 2, 11) AS raw_check
    FROM cuit_digits
), cuit_final AS (
    SELECT n, pref, body,
           CASE WHEN raw_check = 11 THEN 0 WHEN raw_check = 10 THEN 9 ELSE raw_check END AS check_digit
    FROM cuit_check
)
SELECT h.n,
       CONCAT('First', h.n),
       CONCAT('Last', h.n),
       CONCAT('Middle', h.n),
       CASE WHEN MOD(h.n, 401) = 0 THEN CONCAT('bad-email-', h.n)
            WHEN MOD(h.n, 503) = 0 THEN 'duplicate.customer@example.com'
            ELSE CONCAT('customer', h.n, '@example.com') END,
       CASE WHEN MOD(h.n, 97) = 0 THEN CONCAT('DNI-', h.n)
            WHEN MOD(h.n, 89) = 0 THEN '123'
            ELSE LPAD(10000000 + MOD(h3, 89999999), 8, '0') END,
       CASE WHEN MOD(h.n, 137) = 0 THEN '20-12345678-1'
            WHEN MOD(h.n, 211) = 0 THEN 'invalid-cuit'
            ELSE CONCAT(c.pref, '-', c.body, '-',
                        CASE WHEN MOD(h.n, 139) = 0 THEN MOD(c.check_digit + 1, 10)
                             ELSE c.check_digit END) END,
       CASE WHEN MOD(h.n, 89) = 0 THEN '123'
            ELSE CONCAT('+54 11 5', LPAD(MOD(h1, 10000000), 7, '0')) END,
       CASE WHEN MOD(h.n, 113) = 0 THEN 'invalid-phone'
            ELSE CONCAT('(011) 4', LPAD(MOD(h2, 10000000), 7, '0')) END,
       CASE WHEN MOD(h.n, 127) = 0 THEN ''
            ELSE CONCAT('54911', LPAD(MOD(h3, 10000000), 7, '0')) END,
       'ACTIVE',
       ELT(MOD(h1, 5) + 1, 'AR', 'BR', 'US', 'CL', 'UY'),
       DATE_FORMAT(DATE_ADD('1970-01-01', INTERVAL MOD(h2, 18000) DAY), '%Y-%m-%d'),
       CASE WHEN MOD(h.n, 191) = 0 THEN 250 ELSE 18 + MOD(h1, 70) END,
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(h.n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(h.n, 365) HOUR)
FROM cuit_final c
JOIN h ON h.n = c.n;

-- Sales ------------------------------------------------------------------------

INSERT INTO addresses (
    address_id, customer_id, address_type, line1, line2, city, province,
    postal_code, country_code, is_default, created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 7000
), h AS (
    SELECT n, CRC32(CONCAT('addr:', n)) AS h1 FROM seq
)
SELECT n,
       1 + MOD(n - 1, 5000),
       CASE WHEN MOD(n, 2) = 0 THEN 'SHIPPING' ELSE 'BILLING' END,
       CONCAT('Street ', n, ', Floor ', 1 + MOD(h1, 5)),
       CASE WHEN MOD(n, 7) = 0 THEN NULL ELSE CONCAT('Apartment ', 1 + MOD(h1, 20)) END,
       ELT(MOD(h1, 5) + 1, 'Buenos Aires', 'Cordoba', 'Rosario', 'Sao Paulo', 'Santiago'),
       ELT(MOD(h1, 5) + 1, 'BA', 'CBA', 'SF', 'SP', 'RM'),
       LPAD(1000 + MOD(h1, 89999), 5, '0'),
       ELT(MOD(h1, 3) + 1, 'AR', 'BR', 'CL'),
       CASE WHEN MOD(n, 3) = 0 THEN 1 ELSE 0 END,
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO carts (cart_id, customer_id, status_txt, currency_code, expires_at, created_at, updated_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 2500
), h AS (
    SELECT n, CRC32(CONCAT('cart:', n)) AS h1 FROM seq
)
SELECT n,
       1 + MOD(h1, 5000),
       CASE WHEN MOD(n, 13) = 0 THEN 'ABANDONED' ELSE 'OPEN' END,
       ELT(MOD(h1, 4) + 1, 'USD', 'EUR', 'GBP', 'ARS'),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) DAY),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO cart_items (cart_item_id, cart_id, product_id, quantity, unit_price, added_at, created_at, updated_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 9000
), h AS (
    SELECT n,
           CRC32(CONCAT('ci-a:', n)) AS h1,
           CRC32(CONCAT('ci-b:', n)) AS h2
    FROM seq
)
SELECT n,
       1 + MOD(n - 1, 2500),
       1 + MOD(h1, 4000),
       1 + MOD(h2, 5),
       ROUND(5 + MOD(h1, 50000) / 100, 2),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO wishlists (wishlist_id, customer_id, wishlist_name, is_public, created_at, updated_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 1200
), h AS (
    SELECT n, CRC32(CONCAT('wish:', n)) AS h1 FROM seq
)
SELECT n,
       1 + MOD(h1, 5000),
       CONCAT('Wishlist ', n),
       CASE WHEN MOD(n, 5) = 0 THEN 1 ELSE 0 END,
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO coupons (coupon_code, discount_type, discount_value, max_uses, used_count, valid_from, valid_to, created_at, updated_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 40
)
SELECT CONCAT('COUPON-', LPAD(n, 4, '0')),
       CASE WHEN MOD(n, 2) = 0 THEN 'PERCENT' ELSE 'FIXED' END,
       CASE WHEN MOD(n, 2) = 0 THEN 5 + MOD(n, 30) ELSE 10 + MOD(n, 90) END,
       100 + n,
       MOD(n, 100 + n),
       '2025-01-01',
       '2026-12-31',
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 40) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 40) HOUR)
FROM seq;

INSERT INTO promotions (promotion_id, promotion_name, description, discount_percent, starts_at, ends_at, created_at, updated_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 30
)
SELECT n,
       CONCAT('Promotion ', n),
       CONCAT('Seasonal promotion number ', n),
       5 + MOD(n, 40),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL n DAY),
       DATE_ADD('2025-02-01 00:00:00', INTERVAL n DAY),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 30) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 30) HOUR)
FROM seq;

INSERT INTO orders (
    order_id, order_number, customer_id, currency_code, status_txt,
    order_date_text, total_amount, created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 12000
), h AS (
    SELECT n,
           CRC32(CONCAT('ord-a:', n)) AS h1,
           CRC32(CONCAT('ord-b:', n)) AS h2
    FROM seq
)
SELECT n,
       CONCAT('ORD-', LPAD(n, 10, '0')),
       1 + MOD(h1, 5000),
       ELT(MOD(h1, 4) + 1, 'USD', 'EUR', 'GBP', 'ARS'),
       CASE WHEN MOD(n, 11) = 0 THEN 'CANCELLED' ELSE 'COMPLETED' END,
       DATE_FORMAT(DATE_ADD('2025-01-01', INTERVAL MOD(n, 365) DAY), '%Y-%m-%d'),
       CASE WHEN MOD(n, 311) = 0 THEN 99999999.99
            ELSE ROUND(50 + MOD(h2, 500000) / 100, 2) END,
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO order_items (
    order_item_id, order_id, product_id, quantity, unit_price, discount_amount,
    line_total, created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 36000
), h AS (
    SELECT n,
           CRC32(CONCAT('oi-a:', n)) AS h1,
           CRC32(CONCAT('oi-b:', n)) AS h2
    FROM seq
)
SELECT n,
       1 + MOD(n - 1, 12000),
       1 + MOD(h1, 4000),
       1 + MOD(h2, 5),
       ROUND(5 + MOD(h1, 50000) / 100, 2),
       ROUND(MOD(h2, 1000) / 100, 2),
       ROUND(5 + MOD(h1, 50000) / 100, 2) * (1 + MOD(h2, 5)),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO payments (
    payment_id, order_id, payment_method, amount_float, currency_code,
    paid_at, status_txt, created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 10000
), h AS (
    SELECT n, CRC32(CONCAT('pay:', n)) AS h1 FROM seq
)
SELECT n,
       1 + MOD(n - 1, 12000),
       ELT(MOD(h1, 4) + 1, 'CARD', 'TRANSFER', 'CASH', 'WALLET'),
       CASE WHEN MOD(n, 173) = 0 THEN -99.99
            ELSE ROUND(25.5 + MOD(h1, 500000) / 100, 2) END,
       ELT(MOD(h1, 4) + 1, 'USD', 'EUR', 'GBP', 'ARS'),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       CASE WHEN MOD(n, 17) = 0 THEN 'PENDING' ELSE 'CAPTURED' END,
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO invoices (
    invoice_id, order_id, invoice_number, issued_date, due_date, total_amount,
    status_txt, created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 8000
), h AS (
    SELECT n, CRC32(CONCAT('inv:', n)) AS h1 FROM seq
)
SELECT n,
       1 + MOD(n - 1, 12000),
       CONCAT('INV-', LPAD(n, 10, '0')),
       DATE_ADD('2025-01-01', INTERVAL MOD(n, 365) DAY),
       DATE_ADD('2025-02-01', INTERVAL MOD(n, 365) DAY),
       CASE WHEN MOD(n, 197) = 0 THEN -500.00
            ELSE ROUND(100 + MOD(h1, 500000) / 100, 2) END,
       CASE WHEN MOD(n, 19) = 0 THEN 'DRAFT' ELSE 'ISSUED' END,
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO shipments (
    shipment_id, order_id, carrier, tracking_number, shipped_date, delivered_date,
    status_txt, created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 7000
), h AS (
    SELECT n, CRC32(CONCAT('ship:', n)) AS h1 FROM seq
)
SELECT n,
       CASE WHEN MOD(n, 613) = 0 THEN 999999 ELSE 1 + MOD(n - 1, 12000) END,
       ELT(MOD(h1, 4) + 1, 'DHL', 'UPS', 'FedEx', 'Local Courier'),
       CONCAT('TRK-', LPAD(n, 12, '0')),
       DATE_ADD('2025-01-01', INTERVAL MOD(n, 365) DAY),
       CASE WHEN MOD(n, 5) = 0 THEN DATE_ADD('2025-02-01', INTERVAL MOD(n, 365) DAY) ELSE NULL END,
       CASE WHEN MOD(n, 7) = 0 THEN 'DELAYED' ELSE 'DELIVERED' END,
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO returns (
    return_id, order_id, product_id, quantity, reason_code, status_txt,
    created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 2000
), h AS (
    SELECT n, CRC32(CONCAT('ret:', n)) AS h1 FROM seq
)
SELECT n,
       CASE WHEN MOD(n, 151) = 0 THEN 999999 ELSE 1 + MOD(n - 1, 12000) END,
       1 + MOD(h1, 4000),
       1 + MOD(h1, 3),
       ELT(MOD(h1, 4) + 1, 'DAMAGED', 'WRONG_SIZE', 'LATE', 'OTHER'),
       CASE WHEN MOD(n, 9) = 0 THEN 'PENDING' ELSE 'APPROVED' END,
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO reviews (
    review_id, product_id, customer_id, rating, title, body, is_verified,
    created_at, updated_at
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 7000
), h AS (
    SELECT n,
           CRC32(CONCAT('rev-a:', n)) AS h1,
           CRC32(CONCAT('rev-b:', n)) AS h2
    FROM seq
)
SELECT n,
       1 + MOD(h1, 4000),
       1 + MOD(h2, 5000),
       CASE WHEN MOD(n, 233) = 0 THEN 9 ELSE 1 + MOD(h1, 5) END,
       CONCAT('Review title ', n),
       CONCAT('Review body for product ', n, ' generated for demo scans.'),
       CASE WHEN MOD(n, 4) = 0 THEN 0 ELSE 1 END,
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

-- Anomalous and junk tables ----------------------------------------------------

INSERT INTO audit_events (event_time, actor, action, entity_name, entity_id, details, created_at)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 8000
), h AS (
    SELECT n, CRC32(CONCAT('audit:', n)) AS h1 FROM seq
)
SELECT DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR),
       CONCAT('service-account-', 1 + MOD(h1, 20)),
       'LOGIN',
       ELT(MOD(h1, 4) + 1, 'orders', 'customers', 'products', 'payments'),
       MOD(h1, 100000),
       CONCAT('Synthetic audit event ', n),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 365) HOUR)
FROM h;

INSERT INTO `UsrAccount` (
    `UsrID`, `LoginName`, `EmailAddress`, `IsActive`, `PasswordHash`, `CreatedAt`, `UpdatedAt`
)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 300
)
SELECT n,
       CONCAT('user', n),
       CASE WHEN MOD(n, 50) = 0 THEN 'duplicate.user@example.com'
            ELSE CONCAT('user', n, '@example.com') END,
       CASE WHEN MOD(n, 31) = 0 THEN 0 ELSE 1 END,
       CONCAT('synthetic-hash-', MD5(CONCAT('usr:', n))),
       DATE_ADD('2025-01-01 00:00:00', INTERVAL MOD(n, 300) HOUR),
       DATE_ADD('2025-06-01 00:00:00', INTERVAL MOD(n, 300) HOUR)
FROM seq;

INSERT INTO legacy_notes_dump (note_text, source_file, imported_at, raw_line)
WITH RECURSIVE seq(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM seq WHERE n < 600
)
SELECT CONCAT('Unparsed legacy note line ', n),
       'legacy_import_2023.csv',
       DATE_FORMAT(DATE_ADD('2023-08-01 00:00:00', INTERVAL n MINUTE), '%Y-%m-%d %H:%i:%s'),
       n
FROM seq;

-- Validate the deliberately consistent data and re-enable FK enforcement.
SET SESSION FOREIGN_KEY_CHECKS = 1;
SET SESSION cte_max_recursion_depth = 1000;
