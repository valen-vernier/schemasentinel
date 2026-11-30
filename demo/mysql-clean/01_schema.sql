CREATE DATABASE IF NOT EXISTS `demo_clean`
    CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE `demo_clean`;

SET SESSION cte_max_recursion_depth = 100000;

CREATE USER IF NOT EXISTS 'demo_ro'@'%' IDENTIFIED BY 'demo_ro';
REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'demo_ro'@'%';
GRANT SELECT ON `demo_clean`.* TO 'demo_ro'@'%';
GRANT SELECT ON `performance_schema`.setup_consumers TO 'demo_ro'@'%';
GRANT SELECT ON `performance_schema`.events_statements_summary_by_digest TO 'demo_ro'@'%';

CREATE TABLE countries (
    country_ref CHAR(2) NOT NULL PRIMARY KEY,
    label TEXT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE customers (
    customer_id INT AUTO_INCREMENT PRIMARY KEY,
    country_ref CHAR(2) NOT NULL,
    label VARCHAR(80) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY ix_customers_country (country_ref),
    CONSTRAINT fk_customers_country FOREIGN KEY (country_ref) REFERENCES countries (country_ref)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE orders (
    order_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    customer_id INT NOT NULL,
    amount_decimal DECIMAL(12, 2) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY ix_orders_customer (customer_id),
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

INSERT INTO countries (country_ref, label) VALUES
    ('AR', 'Argentina'),
    ('BR', 'Brasil'),
    ('UY', 'Uruguay');

INSERT INTO customers (country_ref, label)
WITH RECURSIVE seq(n) AS (
    SELECT 1
    UNION ALL
    SELECT n + 1 FROM seq WHERE n < 12
)
SELECT ELT(1 + MOD(n, 3), 'AR', 'BR', 'UY'), CONCAT('Customer ', n) FROM seq;

INSERT INTO orders (customer_id, amount_decimal)
WITH RECURSIVE seq(n) AS (
    SELECT 1
    UNION ALL
    SELECT n + 1 FROM seq WHERE n < 20
)
SELECT 1 + MOD(n, 12), 10 + n FROM seq;

ANALYZE TABLE countries, customers, orders;
