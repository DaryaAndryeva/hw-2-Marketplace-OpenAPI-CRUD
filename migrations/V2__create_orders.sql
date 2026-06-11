-- Orders / promo-codes / user-operations schema for §7

-- Расширяем products согласно расширенной схеме.
ALTER TABLE products
    ADD COLUMN IF NOT EXISTS seller_id BIGINT;

ALTER TABLE products
    ALTER COLUMN category TYPE VARCHAR(100);

-- В V1 категория была VARCHAR(255). Сжимаем до требований §6 (1..100).
-- Все существующие строки (длиной <= 255, но без новых ограничений) останутся
-- валидными, новые длиннее 100 не пройдут.

CREATE INDEX IF NOT EXISTS idx_products_seller_id ON products (seller_id);

-- =================== promo_codes ===================

CREATE TABLE promo_codes (
    id               BIGSERIAL    PRIMARY KEY,
    code             VARCHAR(20)  NOT NULL UNIQUE
                     CHECK (code ~ '^[A-Z0-9_]{4,20}$'),
    discount_type    VARCHAR(16)  NOT NULL
                     CHECK (discount_type IN ('PERCENTAGE', 'FIXED_AMOUNT')),
    discount_value   NUMERIC(12, 2) NOT NULL CHECK (discount_value > 0),
    min_order_amount NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (min_order_amount >= 0),
    max_uses         INTEGER      NOT NULL CHECK (max_uses > 0),
    current_uses     INTEGER      NOT NULL DEFAULT 0 CHECK (current_uses >= 0),
    valid_from       TIMESTAMPTZ  NOT NULL,
    valid_until      TIMESTAMPTZ  NOT NULL,
    active           BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT promo_codes_valid_range CHECK (valid_until > valid_from),
    CONSTRAINT promo_codes_uses_cap    CHECK (current_uses <= max_uses)
);

CREATE INDEX idx_promo_codes_active ON promo_codes (active);

CREATE TRIGGER promo_codes_set_updated_at
    BEFORE UPDATE ON promo_codes
    FOR EACH ROW
    EXECUTE FUNCTION trg_set_updated_at();

-- =================== orders ===================

CREATE TABLE orders (
    id              BIGSERIAL    PRIMARY KEY,
    user_id         BIGINT       NOT NULL,
    status          VARCHAR(20)  NOT NULL
                    CHECK (status IN (
                        'CREATED', 'PAYMENT_PENDING', 'PAID',
                        'SHIPPED', 'COMPLETED', 'CANCELED'
                    )),
    promo_code_id   BIGINT       REFERENCES promo_codes (id) ON DELETE SET NULL,
    total_amount    NUMERIC(12, 2) NOT NULL CHECK (total_amount >= 0),
    discount_amount NUMERIC(12, 2) NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX idx_orders_user_id       ON orders (user_id);
CREATE INDEX idx_orders_status        ON orders (status);
CREATE INDEX idx_orders_user_status   ON orders (user_id, status);
CREATE INDEX idx_orders_promo_code_id ON orders (promo_code_id);

CREATE TRIGGER orders_set_updated_at
    BEFORE UPDATE ON orders
    FOR EACH ROW
    EXECUTE FUNCTION trg_set_updated_at();

-- =================== order_items ===================

CREATE TABLE order_items (
    id             BIGSERIAL    PRIMARY KEY,
    order_id       BIGINT       NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    product_id     BIGINT       NOT NULL REFERENCES products (id),
    quantity       INTEGER      NOT NULL CHECK (quantity > 0 AND quantity <= 999),
    price_at_order NUMERIC(12, 2) NOT NULL CHECK (price_at_order > 0)
);

CREATE INDEX idx_order_items_order_id   ON order_items (order_id);
CREATE INDEX idx_order_items_product_id ON order_items (product_id);

-- =================== user_operations ===================

CREATE TABLE user_operations (
    id             BIGSERIAL    PRIMARY KEY,
    user_id        BIGINT       NOT NULL,
    operation_type VARCHAR(20)  NOT NULL
                   CHECK (operation_type IN ('CREATE_ORDER', 'UPDATE_ORDER')),
    created_at     TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- Композитный индекс под rate-limit-запрос
-- (последняя операция данного типа у пользователя).
CREATE INDEX idx_user_ops_user_type_time
    ON user_operations (user_id, operation_type, created_at DESC);
