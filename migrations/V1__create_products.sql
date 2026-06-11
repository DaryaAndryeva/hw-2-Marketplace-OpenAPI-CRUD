-- Initial schema for products
CREATE TABLE products (
    id           BIGSERIAL    PRIMARY KEY,
    name         VARCHAR(255) NOT NULL,
    description  TEXT,
    price        NUMERIC(12, 2) NOT NULL CHECK (price > 0),
    stock        INTEGER      NOT NULL CHECK (stock >= 0),
    category     VARCHAR(255) NOT NULL,
    status       VARCHAR(16)  NOT NULL
                              CHECK (status IN ('ACTIVE', 'INACTIVE', 'ARCHIVED')),
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX idx_products_status   ON products (status);
CREATE INDEX idx_products_category ON products (category);

CREATE OR REPLACE FUNCTION trg_set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER products_set_updated_at
    BEFORE UPDATE ON products
    FOR EACH ROW
    EXECUTE FUNCTION trg_set_updated_at();
