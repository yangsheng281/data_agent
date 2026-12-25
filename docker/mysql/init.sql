SET NAMES utf8mb4;
CREATE DATABASE nova_db DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
GRANT ALL PRIVILEGES ON nova_db.* TO 'kylin'@'%';

USE nova_db;

DROP TABLE IF EXISTS table_info;
CREATE TABLE table_info
(
    id          VARCHAR(64) PRIMARY KEY COMMENT '表编号',
    name        VARCHAR(128) COMMENT '表名称',
    role        VARCHAR(32) COMMENT '表类型(fact/dim)',
    description TEXT COMMENT '表描述'
) COMMENT '元数据-数据表定义表：存储数据仓库中的物理表信息';

DROP TABLE IF EXISTS column_info;
CREATE TABLE column_info
(
    id          VARCHAR(64) PRIMARY KEY COMMENT '列编号',
    name        VARCHAR(128) COMMENT '列名称',
    type        VARCHAR(64) COMMENT '数据类型',
    role        VARCHAR(32) COMMENT '列类型(primary_key,foreign_key,measure,dimension)',
    examples    JSON COMMENT '数据示例',
    description TEXT COMMENT '列描述',
    alias       JSON COMMENT '列别名',
    table_id    VARCHAR(64) COMMENT '所属表编号'
) COMMENT '元数据-列定义表：存储数据表的字段详情及业务属性';

DROP TABLE IF EXISTS metric_info;
CREATE TABLE metric_info
(
    id               VARCHAR(64) PRIMARY KEY COMMENT '指标编码',
    name             VARCHAR(128) COMMENT '指标名称',
    description      TEXT COMMENT '指标描述',
    relevant_columns JSON COMMENT '关联的列',
    alias            JSON COMMENT '指标别名',
    sql_examples     JSON COMMENT '指标示例SQL列表'
) COMMENT '元数据-指标定义表：存储业务指标的定义及计算逻辑';

DROP TABLE IF EXISTS column_metric;
CREATE TABLE column_metric
(
    column_id VARCHAR(64) COMMENT '列编号',
    metric_id VARCHAR(64) COMMENT '指标编号',
    PRIMARY KEY (column_id, metric_id)
) COMMENT '元数据-列指标关联表：建立字段与指标的多对多映射关系';

DROP TABLE IF EXISTS `user`;
CREATE TABLE `user`
(
    id            BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    user_id       VARCHAR(64)  NOT NULL COMMENT '业务用户编号',
    user_name     VARCHAR(128) COMMENT '用户名称',
    password_hash VARCHAR(255) COMMENT 'bcrypt 密码哈希',
    status        VARCHAR(32)  NOT NULL DEFAULT 'active' COMMENT '账号状态',
    role          VARCHAR(32)  NOT NULL DEFAULT 'user' COMMENT '用户角色(admin/user)',
    last_login_at DATETIME(3) COMMENT '最近登录时间',
    created_at    DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '创建时间',
    updated_at    DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3) COMMENT '更新时间',
    UNIQUE KEY uk_user (user_id),
    UNIQUE KEY uk_user_name (user_name)
) COMMENT '系统-用户表：存储用户信息及登录凭证';

DROP TABLE IF EXISTS conversation_session;
CREATE TABLE conversation_session
(
    id                   BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    user_id              BIGINT       NOT NULL COMMENT '所属用户主键',
    thread_id            VARCHAR(64)  NOT NULL COMMENT '业务会话编号',
    checkpoint_thread_id VARCHAR(191) NOT NULL COMMENT 'Redis检查点线程编号',
    session_title        VARCHAR(255) COMMENT '会话标题',
    session_status       VARCHAR(32)  NOT NULL DEFAULT 'active' COMMENT '会话状态',
    last_message_at      DATETIME(3) COMMENT '最后一条消息时间',
    created_at           DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '创建时间',
    updated_at           DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3) COMMENT '更新时间',
    UNIQUE KEY uk_conversation_session (user_id, thread_id),
    UNIQUE KEY uk_conversation_checkpoint_thread (checkpoint_thread_id),
    KEY idx_conversation_session_user (user_id, created_at),
    CONSTRAINT fk_conversation_session_user
        FOREIGN KEY (user_id) REFERENCES `user` (id)
            ON DELETE CASCADE
) COMMENT '对话-会话表：存储用户开启的聊天会话信息';

DROP TABLE IF EXISTS conversation_message;
CREATE TABLE conversation_message
(
    id             BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    session_id     BIGINT      NOT NULL COMMENT '所属会话主键',
    turn_number    INT         NOT NULL COMMENT '会话内轮次',
    message_role   VARCHAR(16) NOT NULL COMMENT '消息角色(user/assistant)',
    content        LONGTEXT    NOT NULL COMMENT '消息内容',
    resolved_query TEXT COMMENT '基于记忆改写后的查询',
    generated_sql  LONGTEXT COMMENT '生成的SQL',
    sql_result     JSON COMMENT 'SQL执行结果',
    created_at     DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '创建时间',
    KEY idx_conversation_message_session (session_id, turn_number, id),
    KEY idx_conversation_message_role (session_id, message_role, created_at),
    CONSTRAINT fk_conversation_message_session
        FOREIGN KEY (session_id) REFERENCES conversation_session (id)
            ON DELETE CASCADE
) COMMENT '对话-消息表：存储会话中的每一轮对话详情';

DROP TABLE IF EXISTS metadata_config;
CREATE TABLE metadata_config
(
    id          BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    config_name VARCHAR(128) NOT NULL COMMENT '配置名称',
    description VARCHAR(255) COMMENT '配置描述',
    content     LONGTEXT     NOT NULL COMMENT '完整 YAML 内容',
    created_by  VARCHAR(64) COMMENT '创建人业务编号',
    updated_by  VARCHAR(64) COMMENT '更新人业务编号',
    created_at  DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '创建时间',
    updated_at  DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3) COMMENT '更新时间',
    KEY idx_metadata_config_updated_at (updated_at)
) COMMENT '元数据-配置文件表：存储元数据同步的 YAML 配置模板';

DROP TABLE IF EXISTS user_column_deny;
DROP TABLE IF EXISTS user_table_permission;

CREATE TABLE user_table_permission
(
    id         BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    user_id    VARCHAR(64) NOT NULL COMMENT '用户业务编号',
    table_id   VARCHAR(64) NOT NULL COMMENT '表编号',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '创建时间',
    UNIQUE KEY uk_user_table (user_id, table_id)
) COMMENT '权限-用户表权限：控制用户可访问的数据表（白名单）';

CREATE TABLE user_column_deny
(
    id         BIGINT PRIMARY KEY AUTO_INCREMENT COMMENT '自增主键',
    user_id    VARCHAR(64) NOT NULL COMMENT '用户业务编号',
    column_id  VARCHAR(64) NOT NULL COMMENT '列编号',
    created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '创建时间',
    UNIQUE KEY uk_user_column (user_id, column_id)
) COMMENT '权限-用户列屏蔽：在已授权表内屏蔽特定字段（黑名单）';

DROP TABLE IF EXISTS skill;
CREATE TABLE skill
(
    id          VARCHAR(64) PRIMARY KEY COMMENT 'Skill编号',
    name        VARCHAR(128) NOT NULL COMMENT 'Skill名称',
    description TEXT COMMENT 'Skill描述',
    category    VARCHAR(64) COMMENT '分类',
    tags        JSON COMMENT '标签列表',
    author      VARCHAR(64) COMMENT '作者/维护者',
    version     VARCHAR(32) COMMENT '版本号',
    created_by  VARCHAR(64) COMMENT '创建人业务编号',
    updated_by  VARCHAR(64) COMMENT '更新人业务编号',
    created_at  DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '创建时间',
    updated_at  DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3) COMMENT '更新时间',
    UNIQUE KEY uk_skill_name (name)
) COMMENT '元数据-技能知识库表：存储业务逻辑知识库定义';
