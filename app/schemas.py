from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["致命", "高", "中", "低"]
BugStatus = Literal["新建", "已驳回", "已确认", "开发中", "待验证", "重新打开", "已关闭"]


class UserResponse(BaseModel):
    id: int
    username: str
    display_name: str
    role: Literal["submitter", "admin", "developer", "verifier"]


class BugCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    reproduction_steps: str = Field(min_length=1)
    expected_result: str = Field(min_length=1)
    actual_result: str = Field(min_length=1)
    severity: Severity


class BugUpdateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1)
    reproduction_steps: str | None = Field(default=None, min_length=1)
    expected_result: str | None = Field(default=None, min_length=1)
    actual_result: str | None = Field(default=None, min_length=1)
    severity: Severity | None = None
    version: int = Field(ge=1)


class BugReviewRequest(BaseModel):
    action: Literal["confirm", "reject"]
    version: int = Field(ge=1)


class BugAssignRequest(BaseModel):
    assignee_id: int = Field(gt=0)
    version: int = Field(ge=1)


class BugStatusUpdateRequest(BaseModel):
    to_status: BugStatus
    version: int = Field(ge=1)


class BugResponse(BaseModel):
    id: int
    title: str
    description: str
    reproduction_steps: str
    expected_result: str
    actual_result: str
    severity: Severity
    status: BugStatus
    submitter_id: int
    submitter_name: str
    assignee_id: int
    assignee_name: str
    created_at: str
    updated_at: str
    version: int


class CommentCreateRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    content: str = Field(min_length=1)


class CommentResponse(BaseModel):
    id: int
    bug_id: int
    author_id: int
    author_name: str
    content: str
    created_at: str


class OperationLogResponse(BaseModel):
    id: int
    bug_id: int
    operator_id: int
    operator_name: str
    action: str
    from_status: BugStatus | None
    to_status: BugStatus | None
    details: str | None
    created_at: str
