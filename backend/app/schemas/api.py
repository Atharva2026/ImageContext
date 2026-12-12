"""Request bodies. Response shapes are plain dicts documented in docs/api.md and the OpenAPI spec."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class CreateAnalysis(BaseModel):
    image_id: str
    mode: Literal["auto", "ui", "diagram", "document", "chart", "general"] = "auto"
    custom_instructions: str | None = Field(None, max_length=500)
    project_id: str | None = None


class AnalysisAccepted(BaseModel):
    analysis_id: str
    status: str
    events_url: str


class EditBlock(BaseModel):
    content: str = Field(max_length=20_000)


class AcceptRegenerated(BaseModel):
    value: Any


Box = list[int]


def _check_box(b: Box) -> Box:
    if len(b) != 4 or not all(0 <= v <= 1000 for v in b) or b[0] + 5 > b[2] or b[1] + 5 > b[3]:
        raise ValueError("box_2d must be [y0, x0, y1, x1] on a 0-1000 grid, at least 5 units each way")
    return b


class RegionAsk(BaseModel):
    box_2d: Box
    question: str | None = Field(None, max_length=500)

    def model_post_init(self, _ctx) -> None:
        _check_box(self.box_2d)


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class UrlCapture(BaseModel):
    url: str = Field(min_length=3, max_length=2000)
    project_id: str | None = None


class NotionConnect(BaseModel):
    token: str = Field(min_length=1, max_length=300)
    parent: str = Field(min_length=1, max_length=500, description="Parent page link or id")


class ElementAdd(BaseModel):
    box_2d: Box
    label: str = Field(min_length=1, max_length=200)
    kind: Literal["text", "button", "input", "icon", "image", "chart", "diagram", "other"] = "other"
    text: str | None = Field(None, max_length=2000)
    confidence: float = Field(0.9, ge=0, le=1)

    def model_post_init(self, _ctx) -> None:
        _check_box(self.box_2d)


class Resolve(BaseModel):
    resolution: Literal["accepted", "kept", "unreadable"]


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field("", max_length=1000)


class ProjectPatch(BaseModel):
    name: str | None = Field(None, max_length=120)
    description: str | None = Field(None, max_length=1000)


class TokenIn(BaseModel):
    label: str = Field("MCP token", max_length=80)
