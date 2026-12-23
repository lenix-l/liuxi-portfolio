-- 电商订单系统初始化脚本（MySQL 8）
CREATE DATABASE IF NOT EXISTS order_db DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE order_db;

CREATE TABLE IF NOT EXISTS product (
    id         BIGINT PRIMARY KEY AUTO_INCREMENT,
    name       VARCHAR(128)   NOT NULL,
    price      DECIMAL(10, 2) NOT NULL,
    stock      INT            NOT NULL DEFAULT 0,
    version    INT            NOT NULL DEFAULT 0 COMMENT '乐观锁版本号',
    created_at DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE = InnoDB;

CREATE TABLE IF NOT EXISTS orders (
    id          BIGINT PRIMARY KEY AUTO_INCREMENT,
    order_no    VARCHAR(40)    NOT NULL UNIQUE,
    user_id     BIGINT         NOT NULL,
    product_id  BIGINT         NOT NULL,
    quantity    INT            NOT NULL,
    amount      DECIMAL(10, 2) NOT NULL,
    status      VARCHAR(32)    NOT NULL DEFAULT 'PENDING_PAY',
    version     INT            NOT NULL DEFAULT 0,
    created_at  DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    paid_at     DATETIME       DEFAULT NULL,
    shipped_at  DATETIME       DEFAULT NULL,
    finished_at DATETIME       DEFAULT NULL,
    cancelled_at DATETIME      DEFAULT NULL,
    KEY idx_user (user_id),
    KEY idx_status (status)
) ENGINE = InnoDB;

CREATE TABLE IF NOT EXISTS order_log (
    id          BIGINT PRIMARY KEY AUTO_INCREMENT,
    order_id    BIGINT       NOT NULL,
    action      VARCHAR(32)  NOT NULL,
    from_status VARCHAR(32)  NOT NULL,
    to_status   VARCHAR(32)  NOT NULL,
    remark      VARCHAR(255) DEFAULT NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_order (order_id)
) ENGINE = InnoDB;

INSERT IGNORE INTO product (id, name, price, stock, version) VALUES
(1, '机械键盘 87 键', 299.00, 100, 0),
(2, '人体工学鼠标', 149.00, 200, 0),
(3, '27 寸 2K 显示器', 1299.00, 50, 0);
