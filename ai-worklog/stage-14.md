# 阶段 14：为 httpx2 依赖修复补充回归测试

- 状态：已完成，未提交 Git

## 提示词内容

> 请为刚才的修改补充单元测试

## 改动性质与测试思路

上一阶段（阶段 13）的修改只涉及测试依赖：`requirements-dev.txt` 由 `httpx` 改为 `httpx2`。没有业务逻辑变化，因此测试围绕该依赖的可观察行为做回归保护：

1. `TestClient` 实际加载的后端必须是 `httpx2`。
2. 重新导入 `starlette.testclient` 时不再产生 `StarletteDeprecationWarning`。

没有为依赖变更虚构业务断言，也未改动业务代码。

## 新增用例

`tests/test_testclient_dependency.py`：

| 用例 | 验证点 |
|---|---|
| `test_testclient_uses_httpx2_backend` | `starlette.testclient.httpx.__name__ == "httpx2"` |
| `test_importing_testclient_emits_no_starlette_deprecation_warning` | 重新导入模块时捕获 `StarletteDeprecationWarning`，断言为空 |

第二个用例通过 `warnings.catch_warnings(record=True)` + `simplefilter("always")` + `importlib.reload`，确保不是依赖告警缓存而“看起来没告警”。

## 运行方式

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v -W "error::starlette.exceptions.StarletteDeprecationWarning"
```

## 验证记录

- 收集 8 个用例，全部通过（原有 6 个历史差异用例 + 新增 2 个）。
- 运行时把 `StarletteDeprecationWarning` 设为错误级别，仍未触发，证明告警确实消失。
- 新用例不访问数据库，不影响正式库。

## 涉及文件

- `tests/test_testclient_dependency.py`（新增）

## Git 提交建议（待确认）

```text
test: 增加 TestClient 使用 httpx2 的回归用例
```
