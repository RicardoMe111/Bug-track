# 阶段 13：修复 Starlette TestClient 弃用告警

- 状态：已完成，未提交 Git

## 提示词内容

> 这个 Starlette 弃用告警是什么？查明原因并修复

## 告警内容

```text
fastapi/testclient.py:1: StarletteDeprecationWarning:
Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
```

## 原因

- 当前环境：`fastapi 0.165.2`、`starlette 1.10.0`、`httpx 0.29.0`。
- Starlette 1.x 的 `TestClient` 已迁移到 `httpx2`（httpx 的 2.x 系列），代码位于 `starlette/testclient.py`：
  - 优先 `import httpx2 as httpx`；
  - 找不到 `httpx2` 时回退到 `import httpx`，并发出该 `StarletteDeprecationWarning`；
  - 两者都没有时直接抛 `RuntimeError`，提示安装 `httpx2`。
- 因此告警不是代码缺陷，而是测试依赖缺失导致的兼容回退提示。此前的 `requirements-dev.txt` 只安装了 `httpx`。

## 修复

1. 安装 Starlette 期望的依赖：

   ```powershell
   .\.venv\Scripts\python.exe -m pip install "httpx2>=2.18"
   ```

2. 更新 `requirements-dev.txt`，把 `httpx` 换成 `httpx2`：

   ```text
   pytest>=8.0
   httpx2>=2.18
   ```

测试代码与业务代码均无需修改；`fastapi.testclient.TestClient` 的用法不变。

## 验证

- `starlette.testclient` 实际加载的后端：`httpx2 2.18.1`。
- 使用 `-W error::starlette.exceptions.StarletteDeprecationWarning` 把该告警视为错误重跑：

  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests -v -W "error::starlette.exceptions.StarletteDeprecationWarning"
  ```

  结果：`6 passed`，无任何警告输出，说明告警确实消失而非被忽略。
- 运行前后正式库 `bugs` 数量保持 3，测试仍完全隔离。

## 说明

- 虚拟环境中旧的 `httpx 0.29.0` 仍残留，但已不被测试依赖；新建环境按 `requirements-dev.txt` 安装只会得到 `httpx2`。
- 仅测试依赖变化，不影响服务运行。

## 涉及文件

- `requirements-dev.txt`（`httpx` → `httpx2`）

## Git 提交建议（待确认）

```text
fix: 测试改用 httpx2 消除 Starlette TestClient 弃用告警
```
