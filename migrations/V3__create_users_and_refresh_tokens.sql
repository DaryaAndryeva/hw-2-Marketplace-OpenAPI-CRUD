-- Users + refresh tokens for §9 (JWT) and §10 (RBAC).

CREATE TABLE users (
    id            BIGSERIAL    PRIMARY KEY,
    email         VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(16)  NOT NULL DEFAULT 'USER'
                  CHECK (role IN ('USER', 'SELLER', 'ADMIN')),
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX idx_users_role ON users (role);

CREATE TRIGGER users_set_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE FUNCTION trg_set_updated_at();

-- Refresh-токены храним по jti, чтобы:
--   * принудительно инвалидировать конкретный токен (revoked = TRUE),
--   * проверять, что переданный refresh всё ещё активен,
--   * не зависеть от секретов клиента.
CREATE TABLE refresh_tokens (
    id         BIGSERIAL   PRIMARY KEY,
    jti        UUID        NOT NULL UNIQUE,
    user_id    BIGINT      NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked    BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_refresh_tokens_user_id ON refresh_tokens (user_id);
CREATE INDEX idx_refresh_tokens_expires ON refresh_tokens (expires_at);

-- Привязываем заказы и продукты к users.
ALTER TABLE orders
    ADD CONSTRAINT orders_user_fk
        FOREIGN KEY (user_id) REFERENCES users (id);

ALTER TABLE products
    ADD CONSTRAINT products_seller_fk
        FOREIGN KEY (seller_id) REFERENCES users (id);
