# 缺陷跟踪系统

基于 FastAPI + SQLite 的缺陷管理服务，使用 `X-User-ID` 模拟四类角色身份，内置缺陷提交、审核、分配、开发、验证、关闭、评论与完整操作历史。前端为原生 HTML + JavaScript，由 FastAPI 静态托管。

## 技术栈

- 后端：Python 3.13 + FastAPI + Uvicorn
- 数据库：SQLite 文件数据库（`data/bug_tracker.db`），重启数据不丢失
- 前端：原生 HTML + JavaScript，无前端框架

## 快速开始

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

访问：

- 缺陷列表：<http://127.0.0.1:8000/>
- 新建缺陷：<http://127.0.0.1:8000/new>
- 接口文档：<http://127.0.0.1:8000/docs>

详情页对缺陷提交人和管理员显示“编辑缺陷”按钮，点击后展开预填表单；已驳回、已关闭缺陷不显示该按钮。

如果本机 `SSLKEYLOGFILE` 指向不存在的路径导致 pip 或脚本报错，可在当前 PowerShell 窗口执行 `$env:SSLKEYLOGFILE=$null` 后重试。该问题与项目代码无关。

## 完整操作流程

所有操作均在页面完成，右上角切换用户即可模拟不同角色。

1. **提交**：切换“提交测试员” → 顶部“新建缺陷” → 填写标题、问题描述、复现步骤、预期结果、实际结果、严重程度 → 提交，自动进入详情页。
2. **筛选查看**：列表页可按状态、严重程度、提交人、负责人组合筛选，点击行进入详情。
3. **编辑正文**：提交人或管理员在详情页点“编辑缺陷”修改内容；已关闭、已驳回不显示该按钮。
4. **确认或驳回**：切换“系统管理员” → 详情页“确认缺陷”或“驳回缺陷”；驳回后流程终止。
5. **分配负责人**：管理员在详情页选择开发人员 → “分配负责人”。
6. **开发处理**：切换“开发人员”（需为当前负责人）→ “开始开发” → “提交验证”。
7. **验证**：切换“验证测试员” → 待验证时点“验证通过并关闭”，或“验证不通过并重新打开”。
8. **重新打开后**：开发人员“重新接手” → 再次“提交验证” → 验证测试员“验证通过并关闭”；此前历史全部保留。
9. **评论**：任意角色在详情页评论框发表评论，已关闭、已驳回也可追加。

每一步状态变更都会写入操作历史，记录操作人、时间、原状态与新状态。

## 预置用户

| ID | 用户名 | 显示名 | 角色 | 权限 |
|---|---|---|---|---|
| 1 | submit_tester | 提交测试员 | submitter | 提交缺陷、查看、评论 |
| 2 | admin | 系统管理员 | admin | 确认/驳回、分配负责人、查看、评论 |
| 3 | developer | 开发人员 | developer | 接手与修复（仅当前负责人）、查看、评论 |
| 4 | verify_tester | 验证测试员 | verifier | 验证通过关闭或重新打开、查看、评论 |

前端右上角可切换用户；接口通过请求头 `X-User-ID` 识别身份。

## 状态流转

```
新建 ──确认──▶ 已确认 ──接手──▶ 开发中 ──提交──▶ 待验证 ──验证通过──▶ 已关闭
 │                                  ▲                  │
 └──驳回──▶ 已驳回（终止）          └──────再次接手────┴──验证不通过──▶ 重新打开
```

所有不在上述路径内的变更返回 HTTP 400；角色不符返回 403；版本冲突返回 409。

## 数据库表

- `users`：预置用户
- `bugs`：缺陷主表，含 `version` 乐观锁字段
- `bug_operation_logs`：操作历史，只追加
- `bug_comments`：评论
- `idempotency_records`：幂等键与首次响应

数据库文件位于 `data/bug_tracker.db`，已加入 `.gitignore`。删除该文件后重启会重建表并重新写入预置用户。

## 接口清单

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/users` | 用户列表 |
| GET | `/api/users/me` | 当前用户 |
| POST | `/api/bugs` | 提交缺陷，需 `Idempotency-Key`，仅 submitter |
| GET | `/api/bugs` | 列表，支持 `status`、`severity`、`submitter_id`、`assignee_id` |
| GET | `/api/bugs/{id}` | 缺陷详情 |
| PATCH | `/api/bugs/{id}` | 编辑缺陷正文，body：可编辑字段 + `version`；仅提交人或 admin |
| POST | `/api/bugs/{id}/review` | 确认/驳回，仅 admin，body：`action`、`version` |
| PATCH | `/api/bugs/{id}/assignee` | 分配负责人，仅 admin，body：`assignee_id`、`version` |
| PATCH | `/api/bugs/{id}/status` | 更新状态，body：`to_status`、`version` |
| POST | `/api/bugs/{id}/comments` | 添加评论 |
| GET | `/api/bugs/{id}/comments` | 评论列表 |
| GET | `/api/bugs/{id}/history` | 完整操作历史 |

## 核心规则实现

- 状态机与角色：`app/bugs.py` 中 `TRANSITION_ROLES` 统一声明合法流转与所需角色。
- 事务一致性：状态更新与日志写入在同一个 `BEGIN IMMEDIATE` 事务内提交，失败整体回滚。
- 乐观锁：UPDATE 同时匹配 `id` 与 `version`，成功后 `version + 1`。
- 幂等：唯一幂等键 + 首次响应 JSON 持久化，重复请求原样返回且不新增数据。
- 历史保留：日志与评论只插入，不提供更新或删除接口。
- 编辑正文：仅缺陷提交人或管理员可编辑，可编辑标题、问题描述、复现步骤、预期结果、实际结果与严重程度；已驳回、已关闭禁止编辑；有实际变化时才递增 `version` 并追加一条 `update` 历史，内容未变化时原样返回。所有编辑请求必须携带当前 `version`，不一致返回 409。

## 测试示例

```powershell
# 用户列表
curl.exe http://127.0.0.1:8000/api/users

# 当前用户
curl.exe -H "X-User-ID: 1" http://127.0.0.1:8000/api/users/me
```

提交缺陷（PowerShell 中建议将 JSON 保存为文件，避免内联引号问题）：

```powershell
curl.exe -X POST `
  -H "Content-Type: application/json" `
  -H "X-User-ID: 1" `
  -H "Idempotency-Key: demo-001" `
  --data-binary "@payload.json" `
  http://127.0.0.1:8000/api/bugs
```

确认缺陷：

```powershell
'{"action":"confirm","version":1}' | curl.exe -X POST `
  -H "Content-Type: application/json" `
  -H "X-User-ID: 2" `
  --data-binary "@-" `
  http://127.0.0.1:8000/api/bugs/1/review
```

## 验证结论

端到端联调共 82 项断言全部通过，覆盖：

- 四类角色权限与拒绝访问
- 全部合法流转与非法跳转
- 幂等并发重放与重启后重放
- 同版本并发更新一成一败（200 / 409）
- 强制日志写入失败时状态与版本同步回滚
- 重新打开后历史完整保留
- 服务重启后缺陷、评论、历史、幂等记录完整

详细记录见 `ai-worklog/` 目录各阶段文档。
