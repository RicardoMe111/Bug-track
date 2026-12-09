import json
from itertools import count

import pytest

BASE_BUG = {
    "title": "结算页金额显示错误",
    "description": "满减后金额未扣除优惠。",
    "reproduction_steps": "1. 加入两件商品\n2. 进入结算页",
    "expected_result": "显示优惠后金额",
    "actual_result": "显示原价",
    "severity": "高",
}

_IDEMPOTENCY_KEY = count(1)


def _create_bug(client, user_id: str = "1") -> dict:
    key = f"test-key-{next(_IDEMPOTENCY_KEY)}"
    response = client.post(
        "/api/bugs",
        json=BASE_BUG,
        headers={"X-User-ID": user_id, "Idempotency-Key": key},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _history(client, bug_id: int) -> list[dict]:
    response = client.get(f"/api/bugs/{bug_id}/history", headers={"X-User-ID": "1"})
    assert response.status_code == 200, response.text
    return response.json()


def _logs_by_action(client, bug_id: int, action: str) -> list[dict]:
    return [log for log in _history(client, bug_id) if log["action"] == action]


def test_update_bug_records_field_diff(client):
    bug = _create_bug(client)

    response = client.patch(
        f"/api/bugs/{bug['id']}",
        json={"title": "新标题", "severity": "致命", "version": 1},
        headers={"X-User-ID": "1"},
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["version"] == 2
    assert data["title"] == "新标题"
    assert data["severity"] == "致命"

    logs = _logs_by_action(client, bug["id"], "update")
    assert len(logs) == 1
    log = logs[0]
    assert log["from_status"] == "新建"
    assert log["to_status"] == "新建"

    details = json.loads(log["details"])
    assert details["type"] == "field_update"
    changes = {change["field"]: change for change in details["changes"]}
    assert set(changes) == {"title", "severity"}

    assert changes["title"]["label"] == "标题"
    assert changes["title"]["from"] == BASE_BUG["title"]
    assert changes["title"]["to"] == "新标题"

    assert changes["severity"]["label"] == "严重程度"
    assert changes["severity"]["from"] == "高"
    assert changes["severity"]["to"] == "致命"


def test_update_diff_only_includes_changed_fields(client):
    bug = _create_bug(client)

    response = client.patch(
        f"/api/bugs/{bug['id']}",
        json={
            "title": BASE_BUG["title"],  # 未变化，不应出现在差异中
            "description": "新描述",
            "version": 1,
        },
        headers={"X-User-ID": "1"},
    )

    assert response.status_code == 200, response.text
    logs = _logs_by_action(client, bug["id"], "update")
    assert len(logs) == 1
    details = json.loads(logs[0]["details"])
    fields = [change["field"] for change in details["changes"]]
    assert fields == ["description"]
    assert details["changes"][0]["from"] == BASE_BUG["description"]
    assert details["changes"][0]["to"] == "新描述"


def test_update_noop_does_not_bump_version_or_log(client):
    bug = _create_bug(client)

    response = client.patch(
        f"/api/bugs/{bug['id']}",
        json={"title": BASE_BUG["title"], "version": 1},
        headers={"X-User-ID": "1"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["version"] == 1
    assert _logs_by_action(client, bug["id"], "update") == []


def test_admin_edit_records_diff(client):
    bug = _create_bug(client)  # 提交人是 user 1

    response = client.patch(
        f"/api/bugs/{bug['id']}",
        json={"actual_result": "管理员修正的实际结果", "version": 1},
        headers={"X-User-ID": "2"},
    )

    assert response.status_code == 200, response.text
    logs = _logs_by_action(client, bug["id"], "update")
    assert len(logs) == 1
    change = json.loads(logs[0]["details"])["changes"][0]
    assert change["field"] == "actual_result"
    assert change["label"] == "实际结果"
    assert change["from"] == BASE_BUG["actual_result"]
    assert change["to"] == "管理员修正的实际结果"


def test_assign_bug_records_assignee_diff(client):
    bug = _create_bug(client)
    assert bug["assignee_name"] == "系统管理员"

    response = client.patch(
        f"/api/bugs/{bug['id']}/assignee",
        json={"assignee_id": 3, "version": 1},
        headers={"X-User-ID": "2"},
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["assignee_name"] == "开发人员"
    assert data["version"] == 2

    logs = _logs_by_action(client, bug["id"], "assign")
    assert len(logs) == 1
    details = json.loads(logs[0]["details"])
    assert details["type"] == "assignee_change"
    assert details["from"] == "系统管理员"
    assert details["to"] == "开发人员"


def test_history_order_and_status_log_has_no_details(client):
    bug = _create_bug(client)
    client.post(
        f"/api/bugs/{bug['id']}/review",
        json={"action": "confirm", "version": 1},
        headers={"X-User-ID": "2"},
    )

    history = _history(client, bug["id"])
    assert [log["id"] for log in history] == sorted(log["id"] for log in history)
    assert [log["action"] for log in history] == ["create", "confirm"]
    assert history[0]["details"] == "提交缺陷"
    # 状态流转日志不携带差异内容，前端据此不渲染展开入口
    assert history[1]["details"] is None


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
