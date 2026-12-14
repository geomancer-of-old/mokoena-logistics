-- Mokoena Logistics — database schema (MySQL 8 / MariaDB 10.6+)
-- Create the database and app user separately (see README); this file only creates tables.

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS customers (
  id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  account_no    VARCHAR(12)  NOT NULL UNIQUE,          -- e.g. MK-100234
  first_name    VARCHAR(60)  NOT NULL,
  last_name     VARCHAR(60)  NOT NULL,
  company       VARCHAR(120) NULL,
  email         VARCHAR(160) NOT NULL,
  phone         VARCHAR(20)  NOT NULL,
  id_number     CHAR(13)     NULL,                     -- SA ID number (personal information under POPIA)
  address_line  VARCHAR(160) NOT NULL,
  suburb        VARCHAR(80)  NOT NULL,
  city          VARCHAR(80)  NOT NULL,
  postal_code   CHAR(4)      NOT NULL,
  is_business   TINYINT(1)   NOT NULL DEFAULT 0,
  created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS portal_users (
  id             INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  customer_id    INT UNSIGNED NOT NULL,
  email          VARCHAR(160) NOT NULL UNIQUE,
  password_hash  VARCHAR(100) NOT NULL,                -- bcrypt
  is_active      TINYINT(1)   NOT NULL DEFAULT 1,
  failed_logins  SMALLINT UNSIGNED NOT NULL DEFAULT 0,
  locked_until   DATETIME     NULL,
  last_login_at  DATETIME     NULL,
  created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_pu_customer FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS shipments (
  id                 INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  tracking_code      VARCHAR(12)  NOT NULL UNIQUE,     -- e.g. MKL-240117
  customer_id        INT UNSIGNED NOT NULL,
  service            ENUM('documents','parcel','pallet') NOT NULL,
  speed              ENUM('same-day','next-day','scheduled') NOT NULL DEFAULT 'next-day',
  status             ENUM('booked','collected','at_depot','in_transit','out_for_delivery','delivered','failed','returned')
                     NOT NULL DEFAULT 'booked',
  origin_suburb      VARCHAR(80)  NOT NULL,
  origin_city        VARCHAR(80)  NOT NULL,
  recipient_name     VARCHAR(120) NOT NULL,
  recipient_phone    VARCHAR(20)  NOT NULL,
  dest_address       VARCHAR(160) NOT NULL,
  dest_suburb        VARCHAR(80)  NOT NULL,
  dest_city          VARCHAR(80)  NOT NULL,
  weight_kg          DECIMAL(7,2) NOT NULL,
  price_zar          DECIMAL(10,2) NOT NULL,
  eta                DATETIME     NULL,
  created_at         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_sh_customer FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE,
  INDEX ix_sh_customer (customer_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS tracking_events (
  id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  shipment_id  INT UNSIGNED NOT NULL,
  status       VARCHAR(40)  NOT NULL,
  location     VARCHAR(80)  NOT NULL,
  note         VARCHAR(200) NULL,                      -- internal; not shown on public tracking
  created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_te_shipment FOREIGN KEY (shipment_id) REFERENCES shipments(id) ON DELETE CASCADE,
  INDEX ix_te_shipment (shipment_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS invoices (
  id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  invoice_no   VARCHAR(16)  NOT NULL UNIQUE,           -- e.g. INV-2026-0412
  customer_id  INT UNSIGNED NOT NULL,
  period       CHAR(7)      NOT NULL,                  -- YYYY-MM
  amount_zar   DECIMAL(10,2) NOT NULL,
  status       ENUM('unpaid','paid','overdue') NOT NULL DEFAULT 'unpaid',
  issued_at    DATE         NOT NULL,
  CONSTRAINT fk_inv_customer FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE,
  INDEX ix_inv_customer (customer_id, issued_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS contact_messages (
  id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name        VARCHAR(120) NOT NULL,
  email       VARCHAR(160) NOT NULL,
  phone       VARCHAR(20)  NULL,
  topic       VARCHAR(40)  NOT NULL,
  message     TEXT         NULL,
  consent     TINYINT(1)   NOT NULL,
  source_ip   VARCHAR(45)  NULL,
  created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
