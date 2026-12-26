# 高校学生活动全流程管理系统

> 2026 程序设计综合实训 · 第二题（难度：较难）
> 讲座 / 宣讲会 / 就业指导会等学生活动的「创建—发布—宣传—报名—签到」全流程管理

## 一、特点

- **零第三方依赖**：只用 Python 3 标准库（`http.server`、`sqlite3`、`hmac`、`zlib`、`zipfile`），不需要安装 Flask/Django、不需要 npm、不需要 MySQL 或 Redis。拷贝文件夹即可运行。
- **图形化界面**：管理端（桌面浏览器）+ 参与端 H5（手机浏览器、微信内置浏览器），服务端渲染页面，无构建步骤。
- **数据落库且满足第三范式**：SQLite 10 张表，外键 + CHECK + 部分唯一索引保证“不重复报名、不超额”。
- **扫码全流程**：宣传页二维码 → 报名页；签到大屏二维码（动态码每 30 秒刷新）→ 签到页；二维码由自研 **QR Code 编码器**（Reed-Solomon 纠错）离线生成。
- **三种签到方式**：基础签到、定位签到（Haversine 距离校验）、动态码签到（30 秒一次性令牌，防截图代签）。
- **可验证**：`tools/api_test.py`（35 条接口用例）、`tools/concurrency_test.py`（并发报名）、`tools/qr_selftest.py`（二维码自检）。

## 二、运行

环境要求：**Python 3.9+**（开发环境为 Python 3.12，Windows 11）。无需安装任何依赖。

```bat
:: Windows：双击「启动系统.bat」，或在命令行执行
python app.py

:: 指定端口 / 只初始化数据 / 重建演示数据
python app.py --port 9000
python app.py --seed-only
python app.py --reset
```

启动后浏览器访问 <http://127.0.0.1:8000/>，控制台会同时打印局域网地址，手机连同一 Wi-Fi 后用该地址即可扫码。

演示账号：

| 账号 | 密码 | 角色 |
| --- | --- | --- |
| admin | admin123 | 超级管理员 |
| teacher | teacher123 | 活动管理员 |
| linlin | linlin123 | 活动管理员 |

> 首次运行会在 `data/` 下自动创建数据库、会话密钥与上传目录，并写入 10 场演示活动（含两场“正在进行中”的活动，用于现场演示扫码签到）。若演示数据的时间已过期，执行 `python app.py --reset` 重建。

## 三、演示路径（约 6 分钟）

1. **登录**：`/admin/login` → admin/admin123 → 数据看板。
2. **看板**：活动/报名/签到统计、近 7 天趋势、状态分布。
3. **创建活动**：活动管理 → 新建活动 → 填写信息 → 选择签到方式（三种）→ 保存并发布。
4. **发布与宣传页**：发布后自动生成宣传页与报名二维码，可预览、复制链接、下载二维码，修改信息后可“重新生成宣传页”（版本 +1、报名数据保留）。
5. **扫码报名**：手机扫宣传页二维码 → 填写姓名/手机号/学院 → 报名成功凭证；再次提交同一手机号会提示“已报名”。
6. **名单与统计**：报名名单 → 统计卡片、学院分布 → 备注 / 取消报名（释放名额）→ 导出 Excel。
7. **签到大屏**：打开“签到大屏”，动态码每 30 秒刷新（倒计时可见），右侧统计每 5 秒更新。
8. **扫码签到**：手机扫大屏二维码 → 输入报名手机号 → 签到成功凭证；大屏与名单同步更新。
9. **定位签到**：切换到定位签到的活动（ACT20261209010），手机签到会申请定位，超出半径被拒绝。
10. **操作日志**：记录创建、发布、取消报名、导出等操作。

## 四、目录结构

```
activity-system/
├── app.py                  入口：初始化数据库、启动 HTTP 服务
├── config.py               路径、端口、会话、签到窗口等配置
├── core/                   基础设施
│   ├── db.py               连接管理、事务（BEGIN IMMEDIATE）、建表
│   ├── http.py             Request/Response、Router、静态资源、ThreadingHTTPServer
│   ├── template.py         轻量模板引擎（变量/条件/循环/包含/转义）
│   ├── auth.py             PBKDF2 口令散列、HMAC 会话签名、登录锁定
│   └── utils.py            时间、校验、Haversine 距离等
├── domain/                 业务层
│   ├── models.py           实体与派生属性（活动状态、名额进度、签到窗）
│   ├── repositories.py     仓储类（全部 SQL 集中于此，参数化查询）
│   ├── activity_service.py     活动创建/编辑/发布/删除/附件
│   ├── registration_service.py 报名、取消、备注、统计、导出
│   ├── checkin_service.py      动态令牌、签到校验、实时统计
│   ├── qr.py               二维码编码器（RS 纠错、掩码选择、SVG/PNG）
│   ├── xlsx.py             XLSX 导出（OOXML + zipfile）
│   └── errors.py           业务异常与错误码
├── web/                    视图层：页面控制器 + JSON 接口 + 路由表
├── templates/              服务端模板（管理端 + 参与端）
├── static/                 CSS / 原生 JS
├── database/
│   ├── schema.sql          建表语句（10 张表，含索引与约束）
│   └── seed.py             演示数据（10 场活动、约 600 条报名）
├── tools/
│   ├── api_test.py         接口与业务规则自动化测试（35 条）
│   ├── concurrency_test.py 并发报名测试
│   ├── qr_selftest.py      二维码编码器自检
│   └── make_screenshots.py 界面截图（Edge 无头模式，报告配图用）
└── data/                   运行时生成：activity.db、uploads/、secret.key
```

## 五、测试

```bat
python app.py --no-browser        :: 先启动服务
python tools/api_test.py          :: 35 条接口用例
python tools/concurrency_test.py  :: 24 线程抢 5 个名额
python tools/qr_selftest.py       :: 二维码格式信息/版本信息/往返/PNG 校验
```

预期结果：接口用例 35 项全部通过；并发测试“报名成功 5 次、提示人数已满 19 次、异常 0 次”；二维码自检“全部自检通过”。

## 六、说明

- `templates/`、`static/`、`database/` 均随源码提供，修改后无需重启即可生效（模板按修改时间重新编译）。
- 定位签到需浏览器定位权限：`127.0.0.1` 属于浏览器认可的安全上下文，可直接定位；若用手机访问局域网 IP，请使用 HTTPS 部署或在浏览器中手动允许定位。
- `demo/login` 免密登录接口仅在设置环境变量 `ACTIVITY_DEMO_LOGIN=1` 时可用（用于自动截图与测试），默认关闭，正式部署请勿开启。
