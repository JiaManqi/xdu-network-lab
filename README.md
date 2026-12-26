<div align="center">

# 高校学生活动全流程管理系统

**2026 程序设计综合实训 · 题目二（难度：较难）**

讲座 / 宣讲会 / 就业指导会等学生活动的「创建 → 发布 → 宣传 → 报名 → 签到 → 统计」全流程管理

[![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MySQL](https://img.shields.io/badge/MySQL-8.0-4479A1?logo=mysql&logoColor=white)](https://www.mysql.com/)
[![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)](#技术亮点)
[![API Tests](https://img.shields.io/badge/API%20tests-35%2F35-brightgreen)](#测试)

</div>

## 目录

- [项目简介](#项目简介)
- [功能特性](#功能特性)
- [界面预览](#界面预览)
- [技术亮点](#技术亮点)
- [技术栈](#技术栈)
- [系统架构](#系统架构)
- [数据库设计](#数据库设计)
- [快速开始](#快速开始)
- [演示路径](#演示路径)
- [测试](#测试)
- [项目结构](#项目结构)
- [接口一览](#接口一览)
- [常见问题](#常见问题)
- [已知限制与后续计划](#已知限制与后续计划)
- [小组分工](#小组分工)

## 项目简介

> 一个**零第三方依赖**的校园活动管理平台：管理端负责活动全流程运营，参与人扫码即可报名与签到。

- **面向用户**：活动管理员（唯一需要登录的角色）与参与学生（**免注册**，凭分享链接或二维码进入）。
- **业务闭环**：创建活动 → 发布并生成宣传页与二维码 → 在线报名（格式 / 重复 / 名额 / 时段四类校验）→ 现场签到（基础 / 定位 / 动态码）→ 名单统计与导出。
- **系统形态**：单进程 Python 服务，自带 HTTP 服务器、路由、模板引擎与 JSON 接口；页面同时适配 PC 与手机，支持局域网手机扫码演示。
- **数据存储**：MySQL 8（InnoDB / utf8mb4，10 张表，外键、CHECK、生成列唯一索引），没有 MySQL 时自动降级到 SQLite 3。

## 功能特性

| 模块 | 主要功能 |
| --- | --- |
| 管理端 | 登录与失败锁定、数据看板（报名趋势 / 状态分布）、活动列表（关键字、类型、状态、时间筛选 + 分页）、新建 / 编辑 / 发布 / 逻辑删除、直播链接与多附件（≤10 MB）、宣传页管理与重新生成、报名名单（统计卡片 / 学院分布 / 备注 / 取消报名 / 导出 Excel）、签到大屏（30 秒动态码 + 实时统计）、操作日志 |
| 参与端（免登录） | 首页活动列表、宣传页、报名页（姓名 / 手机号 / 学院）、报名成功凭证、签到页（基础 / 定位 / 动态码）、签到结果 |
| 可选加分项 | 多条件筛选、直播与附件、报名截止时间、定位签到（可配置半径）、动态码签到（30 秒一次性令牌）——**全部实现** |

## 界面预览

<table>
  <tr>
    <td align="center"><img src="screenshots/02-dashboard.png" width="460" alt="数据看板"><br><sub>数据看板</sub></td>
    <td align="center"><img src="screenshots/08-signboard.png" width="460" alt="签到大屏"><br><sub>签到大屏（30 秒动态码）</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="screenshots/07-registrations.png" width="460" alt="报名名单"><br><sub>报名名单与统计</sub></td>
    <td align="center"><img src="screenshots/12-register.png" width="155" alt="手机报名页">&nbsp;<img src="screenshots/13-register-result.png" width="155" alt="报名凭证"><br><sub>手机报名页 / 报名凭证</sub></td>
  </tr>
</table>

## 技术亮点

- **并发不超额**：报名在事务内先执行 `SELECT … FOR UPDATE` 锁住活动行（隔离级别 `READ COMMITTED`），再判重、计数、写入；`registrations(activity_id, phone_active)` 唯一键兜底。24 线程抢 5 个名额，实测成功 5、已满 19、异常 0，数据库中恰好 5 条。
- **MySQL 版“部分唯一索引”**：MySQL 不支持带 `WHERE` 条件的唯一索引，项目用生成列 `phone_active`（有效报名时等于手机号，取消后为 `NULL`）+ 唯一键 `(activity_id, phone_active)` 等价实现，既防重复报名，又允许取消后重新报名。
- **自研 MySQL 协议客户端**：离线环境无法 `pip install pymysql`，于是按 MySQL 协议自行实现了握手、`mysql_native_password` / `caching_sha2_password`（含 RSA-OAEP 全量认证）、`COM_QUERY`、结果集解析与错误码映射，自检 34 项全部通过。
- **自研二维码编码器**：按 ISO/IEC 18004 实现字节模式、GF(256) 上的 Reed-Solomon 纠错、8 种掩码与惩罚规则、BCH 格式 / 版本信息，输出 SVG 与 PNG，自检脚本用标准常量与 RS 伴随式验证。
- **自研 XLSX 导出**：仅用 `zipfile` 生成 OOXML，不依赖 openpyxl。
- **零依赖运行**：`python app.py` 即可启动，无需 `pip install`，演示机断网也能跑。

## 技术栈

| 层次 | 选型 | 说明 |
| --- | --- | --- |
| 运行环境 | Python 3.9+（开发使用 3.12），仅标准库 | 无第三方依赖 |
| Web 服务 | 自研：多线程 HTTP 服务 + 路由 + 模板引擎 | 服务端渲染，无构建步骤 |
| 数据库 | MySQL 8.0（备用 SQLite 3） | InnoDB / utf8mb4；连不上自动降级并提示 |
| 前端 | HTML5 + CSS3 + 原生 JavaScript | 管理端与移动端自适应 |
| 自研组件 | MySQL 协议客户端 / 二维码编码器 / XLSX 导出 | 算法与协议细节见源码 |
| 测试 | 接口、并发、协议、二维码四类脚本 | 见 [测试](#测试) |

## 系统架构

![系统架构图](screenshots/fig-3-1-architecture.png)

```
表现层  templates/            管理端页面、参与端 H5、签到大屏
接入层  core/http.py          路由、会话 Cookie、静态资源、多线程服务、端口顺延
接口层  web/                  页面控制器 + /api/register、/api/checkin 等 JSON 接口
业务层  domain/*_service.py   活动状态、报名校验、令牌、签到、统计、导出
数据层  domain/repositories.py + core/db.py   参数化 SQL、事务、行锁
存储层  MySQL 8 / SQLite 3 + data/uploads
```

层间单向依赖（`web → service → repository → db`），业务规则集中在一处；HTTP 与模板层都是薄封装，便于离线部署。

## 数据库设计

![ER 图](screenshots/fig-3-5-er.png)

共 **10 张表**、**9 个唯一约束**、**8 个外键**、**10 个查询索引**：

| 表 | 用途 | 关键约束 / 设计 |
| --- | --- | --- |
| `admins` | 管理员 | `username` 唯一；口令用 PBKDF2 散列；`role` / `status` 有 CHECK |
| `activity_types` | 活动类型字典 | `name` 唯一 |
| `colleges` | 学院字典 | `name` 唯一 |
| `activities` | 活动主表 | `code` 唯一；`capacity > 0`；`sign_mode` 三种取值；`deleted` 逻辑删除；签到坐标与半径 |
| `attachments` | 活动附件 | `stored_name` 唯一；`activity_id` 外键（`ON DELETE CASCADE`） |
| `registrations` | 报名记录 | `reg_no` 唯一；`(activity_id, phone_active)` 唯一；`status` CHECK |
| `checkins` | 签到记录 | `registration_id` 唯一（一次报名最多一条签到） |
| `sign_tokens` | 动态签到令牌 | `token` 唯一；30 秒有效期；时间用 `VARCHAR(19)` 保留秒级精度 |
| `operation_logs` | 操作日志 | `admin_id` 外键；`created_at` 索引 |
| `meta` | 元数据 | `meta_key` 主键，记录数据库初始化标记 |

设计原则：

1. **第三范式**：字典独立成表，活动只存 `type_id`、`created_by`，报名只存 `college_id`，签到通过 `registration_id` 关联活动；活动状态、已报名人数都是派生属性，不落库。
2. **约束下沉**：主键、外键、CHECK、唯一约束全部建在数据库层，应用层校验只负责给出友好提示。
3. **并发控制**：报名与签到在事务内对活动行加锁；唯一索引作为最后一道防线。

## 快速开始

### 环境要求

- Python **3.9+**（开发与测试使用 3.12）
- MySQL **8.0**（可选；未安装或连接失败时自动降级 SQLite 3）

### 1. 准备数据库（可选）

```sql
CREATE DATABASE IF NOT EXISTS activity_system
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;

CREATE USER IF NOT EXISTS 'activity'@'localhost' IDENTIFIED BY 'activity123';
CREATE USER IF NOT EXISTS 'activity'@'127.0.0.1' IDENTIFIED BY 'activity123';
GRANT ALL PRIVILEGES ON activity_system.* TO 'activity'@'localhost';
GRANT ALL PRIVILEGES ON activity_system.* TO 'activity'@'127.0.0.1';
FLUSH PRIVILEGES;
```

> 表结构会在首次启动时自动创建（`database/schema_mysql.sql`）。默认账号 `activity / activity123`，可在 `config.py` 或环境变量中修改，**正式部署前请务必替换默认口令**。

### 2. 启动

```bash
python app.py                 # 默认 8000 端口，自动建表 + 写入演示数据
python app.py --port 9000     # 指定端口（端口被占用时会自动向后顺延）
python app.py --db sqlite     # 强制使用 SQLite
python app.py --reset         # 清空并重建演示数据
python app.py --seed-only     # 只初始化数据，不启动服务
```

Windows 下也可以直接双击 `启动系统.bat`。启动后控制台会打印访问地址，例如：

```
  电脑访问：   http://127.0.0.1:8000/
  手机访问：   http://192.168.x.x:8000/   ← 手机与电脑连同一 Wi-Fi，扫码或输入这个地址
```

> 手机上的 `127.0.0.1` 指向手机自己，**扫码请用控制台给出的局域网地址**。系统生成的分享链接与二维码会自动替换为局域网 IP。

### 3. 演示账号

| 账号 | 口令 | 角色 |
| --- | --- | --- |
| `admin` | `admin123` | 超级管理员 |
| `teacher` | `teacher123` | 活动管理员 |
| `linlin` | `linlin123` | 活动管理员 |

> 首次启动会写入 10 场演示活动（含两场“进行中”的活动，供现场扫码签到）和约 600 条报名记录。若演示数据的时间已过期，执行 `python app.py --reset` 重建。

### 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `ACTIVITY_DB` | `auto` | 数据库后端：`mysql` / `sqlite` / `auto`（优先 MySQL，失败自动降级） |
| `ACTIVITY_HOST` | `0.0.0.0` | 监听地址 |
| `ACTIVITY_PORT` | `8000` | 端口 |
| `MYSQL_HOST` | `127.0.0.1` | MySQL 地址 |
| `MYSQL_PORT` | `3306` | MySQL 端口 |
| `MYSQL_USER` | `activity` | MySQL 用户 |
| `MYSQL_PASSWORD` | `activity123` | MySQL 口令 |
| `MYSQL_DATABASE` | `activity_system` | 数据库名 |
| `ACTIVITY_DEMO_LOGIN` | 关闭 | 设为 `1` 时开放 `/demo/login` 免密登录（仅演示 / 自动截图用，默认关闭） |
| `ACTIVITY_SECRET` | 自动生成 | 会话签名密钥；默认首次运行生成并保存到 `data/secret.key` |

## 演示路径

1. **登录**：`/admin/login` → `admin / admin123` → 数据看板。
2. **看板**：活动 / 报名 / 签到统计、近 7 天趋势、状态分布。
3. **创建活动**：活动管理 → 新建活动 → 填写信息 → 选择签到方式 → 保存并发布。
4. **发布与宣传页**：发布后自动生成宣传页与报名二维码，可预览、复制链接、下载二维码；修改后可“重新生成宣传页”（版本 +1，报名数据保留）。
5. **扫码报名**：手机扫宣传页二维码 → 填写姓名 / 手机号 / 学院 → 报名成功凭证；同一手机号重复提交会被拒绝。
6. **名单与统计**：报名名单 → 统计卡片、学院分布 → 备注 / 取消报名（释放名额）→ 导出 Excel。
7. **签到大屏**：动态码每 30 秒刷新（倒计时可见），右侧统计每 5 秒更新。
8. **扫码签到**：手机扫大屏二维码 → 输入报名手机号 → 签到成功凭证，大屏与名单同步更新。
9. **定位签到**：使用定位签到活动（演示数据中的 `ACT20261209010`），超出半径会被拒绝。
10. **操作日志**：记录创建、发布、取消报名、导出等关键操作。

## 测试

先启动服务（默认使用 MySQL），再运行测试脚本：

```bash
python app.py --no-browser        # 启动服务（另开一个终端运行下面的脚本）
python tools/api_test.py          # 35 条接口与业务规则用例
python tools/concurrency_test.py  # 24 线程抢 5 个名额
python tools/qr_selftest.py       # 二维码编码器自检
python tools/mysql_client_test.py # MySQL 协议客户端自检（34 项）
python tools/db_status.py         # 查看当前后端与各表数据量
```

| 脚本 | 覆盖内容 | 预期结果 |
| --- | --- | --- |
| `tools/api_test.py` | 页面、登录锁定、活动状态、报名校验、签到、导出、权限 | 35 / 35 通过 |
| `tools/concurrency_test.py` | 24 线程抢 5 个名额 | 成功 5 · 已满 19 · 异常 0 |
| `tools/mysql_client_test.py` | 两种认证插件（含 RSA-OAEP）、事务、行锁、错误码 | 34 / 34 通过 |
| `tools/qr_selftest.py` | 格式 / 版本常量、往返解码、RS 伴随式、PNG 像素 | 全部通过 |

## 项目结构

```
activity-system/
├── app.py                      入口：建表、演示数据、启动服务（--db 可切后端）
├── config.py                   路径、端口、会话、签到窗口、MySQL 连接等配置
├── core/                       基础设施
│   ├── db.py                   统一数据访问：MySQL / SQLite 后端、事务、行锁
│   ├── mysql_client.py         自研 MySQL 协议客户端（握手 / 认证 / COM_QUERY / 结果集）
│   ├── http.py                 Request/Response、路由、静态资源、多线程服务、端口顺延
│   ├── template.py             轻量模板引擎（变量 / 条件 / 循环 / 包含 / 转义）
│   ├── auth.py                 PBKDF2 口令散列、HMAC 会话签名、登录锁定
│   └── utils.py                时间、校验、Haversine 距离等
├── domain/                     业务层
│   ├── models.py               实体与派生属性（活动状态、名额进度、签到窗）
│   ├── repositories.py         仓储类（SQL 集中于此，参数化查询，活动行加锁）
│   ├── activity_service.py     活动创建 / 编辑 / 发布 / 删除 / 附件
│   ├── registration_service.py 报名、取消、备注、统计、导出
│   ├── checkin_service.py      动态令牌、签到校验、实时统计
│   ├── qr.py                   二维码编码器（RS 纠错、掩码选择、SVG / PNG）
│   ├── xlsx.py                 XLSX 导出（OOXML + zipfile）
│   └── errors.py               业务异常与错误码
├── web/                        视图层：页面控制器 + JSON 接口 + 路由表
├── templates/                  服务端模板（管理端 + 参与端）
├── static/                     CSS / 原生 JS
├── database/
│   ├── schema_mysql.sql        MySQL 8 建表脚本（InnoDB / utf8mb4 / 生成列唯一索引）
│   ├── schema.sql              SQLite 建表脚本（备用后端）
│   └── seed.py                 演示数据（10 场活动、约 600 条报名）
├── screenshots/                界面截图与架构 / ER / 流程图
├── tools/
│   ├── api_test.py             接口与业务规则自动化测试（35 条）
│   ├── concurrency_test.py     并发报名测试
│   ├── qr_selftest.py          二维码编码器自检
│   ├── mysql_client_test.py    MySQL 协议客户端自检（两种认证插件）
│   ├── db_status.py            查看当前后端与数据量
│   ├── db_probe.py             数据库连通性探查
│   └── make_screenshots.py     界面截图（Edge 无头模式）
└── data/                       运行期数据：附件、会话密钥、SQLite 文件（已 .gitignore）
```

## 接口一览

| 类别 | 方法与路径 | 说明 |
| --- | --- | --- |
| 参与端（免登录） | `GET /`、`GET /p/<code>`、`GET /r/<code>`、`GET /s/<code>` | 首页、宣传页、报名页、签到页 |
| 参与端接口 | `POST /api/register`、`POST /api/checkin`、`GET /api/health`、`GET /api/activities/<code>` | JSON，任何人可调用 |
| 管理端页面 | `GET /admin`、`GET /admin/activities`、`GET /admin/registrations`、`GET /admin/logs` | 需会话 Cookie |
| 活动管理 | `POST /admin/activities`、`POST /admin/activities/<id>`、`/publish`、`/delete`、`/poster`、`GET /admin/activities/<id>/qr.png` | 创建、编辑、发布、逻辑删除、重新生成宣传页、二维码 PNG |
| 报名管理 | `POST /api/admin/registrations/<id>/cancel`、`.../remark`、`GET /admin/registrations/export` | 取消报名、备注、导出 Excel |
| 签到管理 | `GET /admin/activities/<id>/signboard`、`GET /api/admin/activities/<id>/sign-token`、`.../sign-stats` | 签到大屏、动态令牌、实时统计 |

## 常见问题

**Q：手机扫码打不开，提示“网站暂无响应”？**
请使用控制台打印的“手机访问”地址（`http://局域网IP:端口/`），并确认手机与电脑在同一个 Wi-Fi。不要用 `127.0.0.1`。若仍打不开，请放行 Windows 防火墙对应端口，或先用手机打开 `http://局域网IP:端口/api/health` 验证连通性。

**Q：控制台提示“MySQL 连接不可用，已自动降级为 SQLite”？**
MySQL 服务未启动、账号未创建或口令不对。启动 `MySQL80` 服务并按上文建库，再执行 `python app.py --reset`；也可以直接用 `--db sqlite`。

**Q：活动都显示“已截止 / 已结束”？**
演示数据的时间已过期，执行 `python app.py --reset` 重建即可。

**Q：端口 8000 被占用？**
程序会自动顺延到 8001、8002…，以控制台输出的地址为准；也可用 `--port 9000` 指定。

**Q：定位签到为什么在手机上不生效？**
浏览器定位要求安全上下文：`127.0.0.1` 可直接定位；手机访问局域网 IP 时需要 HTTPS，或在浏览器中手动允许定位。

**Q：为什么默认关闭 `/demo/login`？**
那是自动化截图用的免密入口，仅在 `ACTIVITY_DEMO_LOGIN=1` 时开放，正式部署不要开启。

## 已知限制与后续计划

- 自研 MySQL 客户端只实现了项目所需的协议子集（非预处理、非压缩、非 SSL、单结果集）；生产环境建议改用官方驱动。
- HTTP 服务与模板引擎面向课程规模，若高并发或公网部署，应换用成熟框架并加连接池、HTTPS 与 CSRF 防护。
- 参与人免注册，身份识别依靠“报名编号 + 手机号”；后续可加短信验证码。
- 后续计划：连接池、短信 / 微信通知、报名审核、热门活动名额 Redis 预扣、更多统计报表。

## 小组分工

| 成员 | 负责内容 |
| --- | --- |
| 吝佳伊 | 需求分析与用例、报名模块、报告第 2 章 |
| 贾曼琪 | 架构与数据库、活动管理、报告第 3 章 |
| 严梦瑶 | 签到与二维码、测试用例、报告第 4、5 章 |
| 王思丁 | 前端样式、演示数据与部署、报告第 6 章 |

> 本项目为 2026 程序设计综合实训课程作品，仅供学习与交流使用；转载请注明出处。
