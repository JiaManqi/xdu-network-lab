-- ---------------------------------------------------------------------------
-- 高校学生活动全流程管理系统 —— 数据库结构（SQLite 3）
--
-- 设计说明：
-- 1. 表结构满足第三范式：每个非主属性完全依赖主键，不存在传递依赖；
--    学院、活动类型等枚举值单独建表，活动表只保存外键，避免冗余与更新异常。
-- 2. 活动状态（未发布/报名中/已截止/已结束）是时间与发布标志的派生属性，
--    不落库，由程序按当前时间实时计算，避免状态与时间不一致。
-- 3. 报名表的"活动编号 + 手机号"在有效报名范围内唯一，用部分唯一索引实现，
--    既保证同一人不可重复报名，又允许取消后重新报名。
-- 4. 签到表以报名编号为唯一外键，一条报名最多对应一条签到记录。
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS meta (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL
);

-- 活动管理员（系统唯一需要登录的角色）
CREATE TABLE IF NOT EXISTS admins (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,                 -- PBKDF2-HMAC-SHA256 散列
    real_name     TEXT    NOT NULL,
    role          TEXT    NOT NULL DEFAULT 'admin', -- super / admin
    status        INTEGER NOT NULL DEFAULT 1,       -- 1 正常 0 停用
    created_at    TEXT    NOT NULL,
    CHECK (role IN ('super', 'admin')),
    CHECK (status IN (0, 1))
);

-- 活动类型字典（讲座/宣讲会/就业指导/其他）
CREATE TABLE IF NOT EXISTS activity_types (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT    NOT NULL UNIQUE,
    sort_no INTEGER NOT NULL DEFAULT 0
);

-- 学院字典
CREATE TABLE IF NOT EXISTS colleges (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT    NOT NULL UNIQUE,
    sort_no INTEGER NOT NULL DEFAULT 0
);

-- 活动主表
CREATE TABLE IF NOT EXISTS activities (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    code              TEXT    NOT NULL UNIQUE,           -- 对外活动编号 ACT20261209001
    title             TEXT    NOT NULL,
    type_id           INTEGER NOT NULL REFERENCES activity_types(id),
    intro             TEXT    NOT NULL DEFAULT '',
    start_time        TEXT    NOT NULL,                  -- YYYY-MM-DD HH:MM
    end_time          TEXT    NOT NULL,
    location          TEXT    NOT NULL,
    register_deadline TEXT    NOT NULL,
    capacity          INTEGER NOT NULL,                  -- 人数上限
    live_url          TEXT,                              -- 直播链接（可选）
    sign_mode         TEXT    NOT NULL DEFAULT 'basic',  -- basic / geo / dynamic
    geo_lat           REAL,                              -- 会场纬度（定位签到时使用）
    geo_lng           REAL,                              -- 会场经度
    geo_radius        INTEGER NOT NULL DEFAULT 500,      -- 允许签到半径（米）
    publish_status    TEXT    NOT NULL DEFAULT 'draft',  -- draft / published
    published_at      TEXT,
    poster_version    INTEGER NOT NULL DEFAULT 0,        -- 每次重新生成宣传页 +1
    poster_updated_at TEXT,
    created_by        INTEGER NOT NULL REFERENCES admins(id),
    created_at        TEXT    NOT NULL,
    updated_at        TEXT    NOT NULL,
    deleted           INTEGER NOT NULL DEFAULT 0,        -- 逻辑删除，报名记录仍可追溯
    CHECK (sign_mode IN ('basic', 'geo', 'dynamic')),
    CHECK (publish_status IN ('draft', 'published')),
    CHECK (capacity > 0),
    CHECK (deleted IN (0, 1))
);

CREATE INDEX IF NOT EXISTS idx_activities_time ON activities(start_time);
CREATE INDEX IF NOT EXISTS idx_activities_type ON activities(type_id);
CREATE INDEX IF NOT EXISTS idx_activities_deleted ON activities(deleted);

-- 活动附件（一场活动可上传多个附件，符合第一范式）
CREATE TABLE IF NOT EXISTS attachments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
    filename    TEXT    NOT NULL,          -- 原始文件名
    stored_name TEXT    NOT NULL UNIQUE,   -- 存储文件名
    size        INTEGER NOT NULL,
    uploaded_at TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_attachments_activity ON attachments(activity_id);

-- 报名记录（参与人免注册，报名记录本身承载身份信息）
CREATE TABLE IF NOT EXISTS registrations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_id INTEGER NOT NULL REFERENCES activities(id),
    reg_no      TEXT    NOT NULL UNIQUE,               -- 报名编号 BK202612090001
    name        TEXT    NOT NULL,
    phone       TEXT    NOT NULL,
    college_id  INTEGER NOT NULL REFERENCES colleges(id),
    status      TEXT    NOT NULL DEFAULT 'valid',      -- valid / cancelled
    remark      TEXT,                                  -- 管理员备注
    source      TEXT    NOT NULL DEFAULT 'web',        -- web / admin
    created_at  TEXT    NOT NULL,
    cancelled_at TEXT,
    CHECK (status IN ('valid', 'cancelled'))
);

CREATE UNIQUE INDEX IF NOT EXISTS uk_registration_phone
    ON registrations(activity_id, phone) WHERE status = 'valid';
CREATE INDEX IF NOT EXISTS idx_registrations_activity ON registrations(activity_id, status);
CREATE INDEX IF NOT EXISTS idx_registrations_phone ON registrations(phone);

-- 签到记录（一条有效报名最多签到一次）
CREATE TABLE IF NOT EXISTS checkins (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    registration_id INTEGER NOT NULL UNIQUE REFERENCES registrations(id),
    checkin_time    TEXT    NOT NULL,
    method          TEXT    NOT NULL,   -- basic / geo / dynamic
    lat             REAL,               -- 参与人上报的纬度
    lng             REAL,               -- 参与人上报的经度
    distance        INTEGER,            -- 与会场的距离（米）
    CHECK (method IN ('basic', 'geo', 'dynamic'))
);

-- 动态签到令牌（由签到大屏定时申请，30 秒过期）
CREATE TABLE IF NOT EXISTS sign_tokens (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
    token       TEXT    NOT NULL UNIQUE,
    issued_at   TEXT    NOT NULL,
    expires_at  TEXT    NOT NULL,
    used_count  INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_sign_tokens_activity ON sign_tokens(activity_id, expires_at);

-- 操作日志（关键管理操作留痕）
CREATE TABLE IF NOT EXISTS operation_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    admin_id    INTEGER REFERENCES admins(id),
    action      TEXT    NOT NULL,
    target_type TEXT    NOT NULL,
    target_id   TEXT,
    detail      TEXT,
    created_at  TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_logs_created ON operation_logs(created_at);
