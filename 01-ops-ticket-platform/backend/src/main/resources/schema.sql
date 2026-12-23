-- 智能运维工单平台初始化脚本（MySQL 8）
CREATE DATABASE IF NOT EXISTS ops_ticket DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE ops_ticket;

CREATE TABLE IF NOT EXISTS sys_user (
    id          BIGINT PRIMARY KEY AUTO_INCREMENT,
    username    VARCHAR(64)  NOT NULL UNIQUE,
    password    VARCHAR(100) NOT NULL,
    nickname    VARCHAR(64)  NOT NULL,
    dept        VARCHAR(64)  DEFAULT NULL,
    enabled     TINYINT(1)   NOT NULL DEFAULT 1,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE = InnoDB;

CREATE TABLE IF NOT EXISTS sys_role (
    id          BIGINT PRIMARY KEY AUTO_INCREMENT,
    code        VARCHAR(64) NOT NULL UNIQUE,
    name        VARCHAR(64) NOT NULL
) ENGINE = InnoDB;

CREATE TABLE IF NOT EXISTS sys_permission (
    id          BIGINT PRIMARY KEY AUTO_INCREMENT,
    code        VARCHAR(64) NOT NULL UNIQUE COMMENT '接口权限点，如 ticket:claim',
    name        VARCHAR(64) NOT NULL,
    type        VARCHAR(16) NOT NULL COMMENT 'API / MENU',
    path        VARCHAR(128) DEFAULT NULL COMMENT '菜单路由或接口路径'
) ENGINE = InnoDB;

CREATE TABLE IF NOT EXISTS sys_user_role (
    user_id BIGINT NOT NULL,
    role_id BIGINT NOT NULL,
    PRIMARY KEY (user_id, role_id)
) ENGINE = InnoDB;

CREATE TABLE IF NOT EXISTS sys_role_permission (
    role_id       BIGINT NOT NULL,
    permission_id BIGINT NOT NULL,
    PRIMARY KEY (role_id, permission_id)
) ENGINE = InnoDB;

CREATE TABLE IF NOT EXISTS ops_ticket (
    id            BIGINT PRIMARY KEY AUTO_INCREMENT,
    ticket_no     VARCHAR(32)  NOT NULL UNIQUE,
    title         VARCHAR(128) NOT NULL,
    content       TEXT         NOT NULL,
    category      VARCHAR(32)  NOT NULL DEFAULT 'OTHER',
    priority      VARCHAR(16)  NOT NULL DEFAULT 'MEDIUM',
    status        VARCHAR(32)  NOT NULL DEFAULT 'PENDING_ACCEPT',
    creator_id    BIGINT       NOT NULL,
    assignee_id   BIGINT       DEFAULT NULL,
    version       INT          NOT NULL DEFAULT 0 COMMENT '乐观锁版本号',
    ai_category   VARCHAR(32)  DEFAULT NULL,
    ai_suggestion VARCHAR(512) DEFAULT NULL,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    accepted_at   DATETIME     DEFAULT NULL,
    finished_at   DATETIME     DEFAULT NULL,
    KEY idx_status (status),
    KEY idx_assignee (assignee_id)
) ENGINE = InnoDB;

CREATE TABLE IF NOT EXISTS ticket_log (
    id          BIGINT PRIMARY KEY AUTO_INCREMENT,
    ticket_id   BIGINT       NOT NULL,
    action      VARCHAR(32)  NOT NULL,
    from_status VARCHAR(32)  NOT NULL,
    to_status   VARCHAR(32)  NOT NULL,
    operator_id BIGINT       NOT NULL,
    remark      VARCHAR(255) DEFAULT NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_ticket (ticket_id)
) ENGINE = InnoDB;

-- 基础数据：密码均为 123456（BCrypt 加密）
INSERT IGNORE INTO sys_user (id, username, password, nickname, dept) VALUES
(1, 'admin',  '$2a$10$N.zmdr9k7uOCQb376NoUnuTJ8iAt6Z5EHsM8lE9lBOsl7iKTVKIUi', '系统管理员', '运维部'),
(2, 'engineer', '$2a$10$N.zmdr9k7uOCQb376NoUnuTJ8iAt6Z5EHsM8lE9lBOsl7iKTVKIUi', '运维工程师', '运维部'),
(3, 'reporter', '$2a$10$N.zmdr9k7uOCQb376NoUnuTJ8iAt6Z5EHsM8lE9lBOsl7iKTVKIUi', '报障用户', '业务部');

INSERT IGNORE INTO sys_role (id, code, name) VALUES
(1, 'ADMIN', '管理员'),
(2, 'ENGINEER', '运维工程师'),
(3, 'REPORTER', '报障用户');

INSERT IGNORE INTO sys_permission (id, code, name, type, path) VALUES
(1, 'ticket:create', '创建工单', 'API', '/api/tickets'),
(2, 'ticket:view',   '查看工单', 'API', '/api/tickets'),
(3, 'ticket:claim',  '领取工单', 'API', '/api/tickets/*/claim'),
(4, 'ticket:handle', '处理/验收工单', 'API', '/api/tickets/*/actions'),
(5, 'menu:tickets',  '工单列表菜单', 'MENU', '/tickets'),
(6, 'menu:users',    '用户管理菜单', 'MENU', '/users');

INSERT IGNORE INTO sys_user_role (user_id, role_id) VALUES (1, 1), (2, 2), (3, 3);

INSERT IGNORE INTO sys_role_permission (role_id, permission_id) VALUES
(1, 1), (1, 2), (1, 3), (1, 4), (1, 5), (1, 6),
(2, 1), (2, 2), (2, 3), (2, 4), (2, 5),
(3, 1), (3, 2), (3, 5);
