"""Output schema (blueprint §6): one envelope, a discriminated union of mode payloads, versioned.

Two views of the same classes:
- the *stored* schema (these Pydantic models), which includes code-owned fields;
- the *model-facing* JSON Schema (`model_schema(mode)`), which drops code-owned fields
  (`verified`, `palette`, `image_meta`, verification readings) so the model cannot fill them.
"""

from __future__ import annotations

import copy
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "2.1"
Mode = Literal["ui", "diagram", "document", "chart", "general"]

# Fields that code fills. They are removed from the schema sent to the model.
CODE_OWNED = {"verified", "palette", "image_meta", "first_reading", "re_read", "resolution", "schema_version"}


class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Evidence(_Base):
    id: str = Field(description='Stable element id, "el_<n>", unique across the whole document.')
    box_2d: list[int] | None = Field(
        None,
        description="Bounding box [ymin, xmin, ymax, xmax], each normalised to 0-1000. null if not locatable.",
    )
    confidence: float = Field(
        ge=0, le=1, description="How sure you are this item is present and read correctly."
    )
    verified: bool = False  # set by stage 8, never by the model


class TextItem(Evidence):
    text: str = Field(description='Exact visible text. Use "UNREADABLE" if you cannot read it; never guess.')
    role: Literal["heading", "body", "label", "caption", "button", "list_item", "other"]


class Region(Evidence):
    name: str = Field(description='Layout region, e.g. "sidebar", "header", "main content".')


class UIComponent(Evidence):
    kind: Literal["button", "input", "nav", "card", "image", "text", "icon", "list", "chart", "other"]
    label: str | None = Field(None, description="Visible label or a short description.")
    parent_id: str | None = Field(None, description="id of the containing component or region, for the tree.")


class UIPayload(_Base):
    mode: Literal["ui"] = "ui"
    layout_type: str = Field(description='e.g. "sidebar + main", "single column", "grid".')
    regions: list[Region]
    components: list[UIComponent]
    typography_hints: list[str] = Field(description='e.g. "large bold sans-serif headings".')
    interactions: list[str] = Field(description="Likely interactions, e.g. \"'Book flight' opens booking\".")


class Relationship(_Base):
    from_id: str
    to_id: str
    label: str | None = None


class DiagramPayload(_Base):
    mode: Literal["diagram"] = "diagram"
    entities: list[TextItem]
    relationships: list[Relationship] = Field(description="Edges between entity ids.")
    process_steps: list[str]
    explanation: str = Field(description="Plain explanation of what the diagram shows.")


class DetectedObject(Evidence):
    label: str


class Equation(Evidence):
    latex: str


class Table(Evidence):
    caption: str | None = Field(None, description="The table's title or the heading above it, if any.")
    has_header: bool = Field(False, description="true if the first row is a header row.")
    rows: list[list[str]] = Field(
        description='Cell text row by row, exactly as shown. Every row has the same number of cells; use "" for an '
        'empty cell and "UNREADABLE" for one you cannot read.'
    )


class DocumentPayload(_Base):
    mode: Literal["document"] = "document"
    handwritten: bool
    language: str = Field(description="ISO 639-1 code of the main language.")
    equations: list[Equation]
    figures: list[DetectedObject] = Field(description="Sketches, diagrams or images inside the page.")


class Axis(_Base):
    label: str | None = None
    unit: str | None = None


class DataPoint(_Base):
    x: str
    y: float


class Series(Evidence):
    name: str
    points: list[DataPoint] = Field(description="Approximate values read from the chart.")


class ChartPayload(_Base):
    mode: Literal["chart"] = "chart"
    chart_type: Literal["line", "bar", "column", "pie", "scatter", "area", "other"]
    title: str | None = None
    x_axis: Axis
    y_axis: Axis
    series: list[Series]
    trends: list[str] = Field(description="Trends that are visible or stated, not speculation.")
    explanation: str


class GeneralPayload(_Base):
    mode: Literal["general"] = "general"
    scene: str
    objects: list[DetectedObject]


Payload = Annotated[
    UIPayload | DiagramPayload | DocumentPayload | ChartPayload | GeneralPayload, Field(discriminator="mode")
]
PAYLOADS: dict[str, type[BaseModel]] = {
    "ui": UIPayload,
    "diagram": DiagramPayload,
    "document": DocumentPayload,
    "chart": ChartPayload,
    "general": GeneralPayload,
}


class Uncertain(_Base):
    ref_id: str | None = Field(None, description="id of the item this is about, if any.")
    note: str = Field(description='e.g. "second line partly illegible".')
    # filled by the verification pass and by the user, never by the model:
    first_reading: str | None = None
    re_read: str | None = None
    resolution: Literal["accepted", "kept", "unreadable"] | None = None


class PaletteEntry(_Base):
    hex: str
    share: float


class ContextDoc(_Base):
    schema_version: Literal["2.1"] = SCHEMA_VERSION
    image_type: str = Field(description='What the image is, e.g. "web dashboard screenshot".')
    title: str = Field(
        description="A short title (3-7 words). Wrap exactly one evocative word in {braces}, e.g. "
        '"A travel dashboard, {mid-booking}".'
    )
    summary: str = Field(description="2-3 sentences. Only what is visible.")
    text: list[TextItem] = Field(description="Visible text in reading order.")
    tags: list[str]
    uncertain: list[Uncertain] = Field(description="Anything partly illegible, cut off or ambiguous.")
    tables: list[Table] = Field(
        default_factory=list,
        description="Every table or grid of rows and columns (data tables, lists laid out in columns, "
        "spreadsheets). Empty if there are none.",
    )
    payload: Payload
    # filled by code, not by the model:
    palette: list[PaletteEntry] = []
    image_meta: dict[str, Any] = {}

    @property
    def mode(self) -> str:
        return self.payload.mode


# ── Model-facing schema ──────────────────────────────────────────────────────────────────────────


def _deref(node: Any, defs: dict) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            return _deref(copy.deepcopy(defs[node["$ref"].split("/")[-1]]), defs)
        return {k: _deref(v, defs) for k, v in node.items() if k != "$defs"}
    if isinstance(node, list):
        return [_deref(v, defs) for v in node]
    return node


def _strip(node: Any) -> Any:
    """Drop code-owned properties and simplify for providers' structured-output subset."""
    if isinstance(node, dict):
        node = {k: v for k, v in node.items() if k not in ("title", "default")}
        if "properties" in node:
            node["properties"] = {k: _strip(v) for k, v in node["properties"].items() if k not in CODE_OWNED}
            node["required"] = [k for k in node.get("required", []) if k in node["properties"]]
        return {k: (_strip(v) if k != "properties" else v) for k, v in node.items()}
    if isinstance(node, list):
        return [_strip(v) for v in node]
    return node


def _model_doc_class(mode: str) -> type[BaseModel]:
    payload_cls = PAYLOADS[mode]
    fields = {
        name: (f.annotation, f) for name, f in ContextDoc.model_fields.items() if name not in CODE_OWNED
    }
    fields["payload"] = (payload_cls, Field(description=f"Mode-specific details for '{mode}'."))
    from pydantic import create_model

    return create_model(f"ModelContext_{mode}", __base__=_Base, **fields)  # type: ignore[call-overload]


_SCHEMA_CACHE: dict[str, dict] = {}


def model_schema(mode: str) -> dict:
    """JSON Schema sent to the model for one mode: no $refs, no code-owned fields, all properties required."""
    if mode not in _SCHEMA_CACHE:
        raw = _model_doc_class(mode).model_json_schema()
        schema = _strip(_deref(raw, raw.get("$defs", {})))
        _require_all(schema)
        _SCHEMA_CACHE[mode] = schema
    return copy.deepcopy(_SCHEMA_CACHE[mode])


def _require_all(node: Any) -> None:
    """Every property required (nullable ones may be null): shallow, predictable output."""
    if isinstance(node, dict):
        if "properties" in node:
            node["required"] = list(node["properties"].keys())
        for v in node.values():
            _require_all(v)
    elif isinstance(node, list):
        for v in node:
            _require_all(v)


def section_schema(mode: str, path: str) -> dict:
    """Model-facing schema for one block path, used by 'regenerate block'."""
    full = model_schema(mode)
    head, _, rest = path.partition(".")
    node = full["properties"][head]
    if rest:
        node = node["properties"][rest]
    return {"type": "object", "properties": {"value": node}, "required": ["value"]}


ROUTER_LABELS = ["ui", "diagram", "document", "chart", "general"]


class RouteResult(_Base):
    type: Literal["ui", "diagram", "document", "chart", "general"]
    confidence: float = Field(ge=0, le=1)
    secondary_type: Literal["ui", "diagram", "document", "chart", "general"] | None = None


def router_schema() -> dict:
    raw = RouteResult.model_json_schema()
    schema = _strip(_deref(raw, raw.get("$defs", {})))
    _require_all(schema)
    return schema


# ── Migrations of stored documents ───────────────────────────────────────────────────────────────


def migrate_doc(data: dict) -> dict:
    """Old schema versions get a migration so stored analyses never break (blueprint §6)."""
    version = data.get("schema_version", "1.0")
    if version == "1.0":  # v1 stored free-text "confidence notes" and had no payload union
        data = {
            "schema_version": "2.1",
            "image_type": data.get("image_type", "image"),
            "title": data.get("title", "Untitled {image}"),
            "summary": data.get("summary", ""),
            "text": [],
            "tags": data.get("tags", []),
            "uncertain": [{"ref_id": None, "note": n} for n in data.get("confidence_notes", [])],
            "payload": {"mode": "general", "scene": data.get("summary", ""), "objects": []},
            "palette": data.get("palette", []),
            "image_meta": data.get("image_meta", {}),
        }
        return data
    if version == "2.0":  # 2.0 kept tables inside the document payload only
        data = copy.deepcopy(data)
        payload = data.get("payload") or {}
        data["tables"] = data.get("tables") or payload.pop("tables", None) or []
        payload.pop("tables", None)
        data["schema_version"] = "2.1"
    return data


def load_doc(data: dict) -> ContextDoc:
    return ContextDoc.model_validate(migrate_doc(data))
