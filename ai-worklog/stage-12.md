# 阶段 12：为操作历史差异补充单元测试

- 状态：已完成，未提交 Git

## 提示词内容

> 请为刚才的修改补充单元测试

## 背景与范围

上一阶段（阶段 11）的改动：编辑缺陷与分配负责人时，把“字段/负责人的修改前、修改后”以 JSON 写入操作日志的 `details` 字段，前端据此展开查看差异。

本阶段只为上述新增/变更行为补最小必要的后端单元测试，不引入额外框架，不修改业务源码。前端的展开/收起渲染已在阶段 11 通过真实浏览器验证，此处不重复用 Node 工具链覆盖。

## 新增内容

- `requirements-dev.txt`：测试依赖 `pytest`、`httpx`。
- `tests/__init__.py`、`tests/conftest.py`：`client` 夹具把 `app.database.DATABASE_PATH` 替换为 `tmp_path` 下的临时 SQLite 文件，每个测试互不污染，且不触碰正式库 `data/bug_tracker.db`。
- `tests/test_history_details.py`：6 个用例。

## 用例清单

| 用例 | 验证点 |
|---|---|
| `test_update_bug_records_field_diff` | 编辑后 `details` 为 `field_update`，含字段、标签、修改前、修改后；版本 +1 |
| `test_update_diff_only_includes_changed_fields` | 未变化的字段不出现在差异中 |
| `test_update_noop_does_not_bump_version_or_log` | 内容无变化时版本不递增、不写 update 日志 |
| `test_admin_edit_records_diff` | 管理员（非提交人）编辑也能正确记录差异 |
| `test_assign_bug_records_assignee_diff` | 分配后 `details` 为 `assignee_change`，from/to 为负责人姓名 |
| `test_history_order_and_status_log_has_no_details` | 历史按 id 升序；create 保留原文字、状态流转日志 `details` 为 None |

## 运行方式

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests -v
```

## 验证记录

- 6 passed，耗时约 0.7s。
- 有一条 Starlette 弃用告警（`httpx` 与 `starlette.testclient`），不影响通过；后续 Starlette 新版本可能要求 `httpx2`。
- 运行前后对比正式库 `bugs` 数量：3 → 3，确认测试完全隔离、未污染正式数据。

## 涉及文件

- `requirements-dev.txt`（新增）
- `tests/__init__.py`、`tests/conftest.py`、`tests/test_history_details.py`（新增）

## Git 提交建议（待确认）

```text
test: 补充操作历史差异的单元测试
```
