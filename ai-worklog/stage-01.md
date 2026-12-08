# 阶段 01：工程骨架、持久化与用户身份

- 日期：2026-12-07
- 状态：已完成，等待用户确认后进入下一阶段

## 提示词内容

> 按照以上的要求，给我生成出来这一套系统。
>
> 分阶段交付：每次只完成一个模块，先讲设计思路，再给代码，经确认后再进入下一模块，禁止一次性输出完整项目。
>
> 本阶段范围：Python + FastAPI、文件型 SQLite、预置 4 类角色用户、基于 X-User-ID 的身份识别，以及用户列表和当前用户接口。

## AI 设计思路

1. 先提供可独立启动和验证的后端骨架，再按阶段增加缺陷业务，避免一次性交付不可分步验收的大块代码。
2. 第一阶段建立全部 5 张业务表，后续阶段只增加业务逻辑，避免反复修改表结构。
3. 使用 Python 标准库 sqlite3 显式控制连接、事务和 SQL，便于后续严格实现状态变更与日志同事务、幂等写入及乐观锁。
4. 用户列表无需身份请求头，以便前端首次加载时能够选择用户；当前用户接口强制校验 X-User-ID。

## 设计决策

- 数据库文件：`data/bug_tracker.db`，非内存数据库，路径可通过 `BUG_TRACKER_DB_PATH` 覆盖。
- 角色值：`submitter`、`admin`、`developer`、`verifier`，数据库 CHECK 约束限制合法角色。
- 预置用户：1=提交测试员，2=系统管理员，3=开发人员，4=验证测试员。
- 初始化使用 `INSERT OR IGNORE`，重启不会清空或重复插入用户。
- 每连接启用外键与 5 秒 busy timeout，初始化时启用 WAL。
- `bugs.assignee_id` 设计为非空；后续创建缺陷时默认负责人为管理员（ID=2），管理员再执行分配。
- `idempotency_records` 同时保存缺陷 ID 与首次响应 JSON，后续可原样返回首次创建结果。
- 操作日志只允许追加，不设计更新或删除接口。

## 本阶段代码

- `app/main.py`：FastAPI 应用与启动初始化。
- `app/database.py`：SQLite 连接、5 张表、索引及预置用户。
- `app/dependencies.py`：X-User-ID 解析与用户校验。
- `app/schemas.py`：用户响应模型。
- `app/users.py`：用户列表与当前用户接口。
- `requirements.txt`：后端依赖。
- `.gitignore`：虚拟环境、缓存和 SQLite 运行文件。

## 安装与启动

```powershell
python -m venv .venv
$env:SSLKEYLOGFILE=$null
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

说明：仅当本机 `SSLKEYLOGFILE` 指向无效路径时，才需要在当前 PowerShell 窗口清除该变量；没有此问题可省略对应命令。

## 验证记录

- `GET /api/users`：HTTP 200，返回 4 个预置用户。
- `GET /api/users/me`，`X-User-ID: 1`：HTTP 200，返回提交测试员。
- 缺少 `X-User-ID`：HTTP 401，返回“缺少 X-User-ID 请求头”。
- `X-User-ID: 999`：HTTP 401，返回“用户不存在”。
- 停止并重启服务后再次查询：4 个用户完整保留。
- 直接读取 `data/bug_tracker.db`：确认 5 张业务表均已创建，用户数为 4。

## 环境问题与处理

- 问题：首次创建虚拟环境和安装依赖失败。
- 根因：本机 `SSLKEYLOGFILE` 指向不存在的目录，pip 初始化 SSL 上下文时报错。
- 处理：只在安装命令所在 PowerShell 进程内清除该变量，未修改系统环境变量。

## Git 提交建议

```text
feat: 搭建 FastAPI、SQLite 持久化与用户身份基础模块
```

## 下一阶段（待确认）

实现缺陷提交、Idempotency-Key 幂等控制、创建日志、缺陷列表多条件筛选和单条详情查询。
