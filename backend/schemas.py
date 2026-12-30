from enum import Enum
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class Label(str, Enum):
    CONFIRMED = "CONFIRMED"
    DRAFT = "DRAFT"
    MISSING = "MISSING"


class BriefItem(BaseModel):
    id: Optional[int] = None
    category: str = Field(..., min_length=1, max_length=100)
    value: str = Field(..., min_length=1, max_length=500)
    label: Label
    source_quote: Optional[str] = None
    conflict_quote: Optional[str] = None  # Used for Improvement 3 (contradictions)
    question: Optional[str] = None
    edited_by_user: bool = False
    source: str = "none"
    needs_clarification: bool = False
    dismissed: bool = False
    pending_value: Optional[str] = None
    delivery_status: str = "not_started"
    evidence: List[dict] = []


class BriefQuestion(BaseModel):
    id: Optional[int] = None
    text: str
    related_item_category: str
    priority: int = Field(default=3, ge=1, le=5)  # 1 = highest priority
    answered: bool = False


class BriefVersion(BaseModel):
    id: Optional[int] = None
    brief_snapshot_json: str
    client_reply: Optional[str] = None
    changes_summary: Optional[str] = None


class CreateBriefRequest(BaseModel):
    original_text: str = Field(..., min_length=1, max_length=5000)

    @field_validator("original_text")
    @classmethod
    def must_not_be_blank(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Client message cannot be empty.")
        return stripped


class UpdateItemRequest(BaseModel):
    # Status and quotes are decided by the server; extra client fields are ignored.
    value: str = Field(..., max_length=500)


class AddItemRequest(BaseModel):
    category: Literal["definition_of_done", "pages_and_features"]
    value: str = Field(..., min_length=1, max_length=500)


class DeliveryRequest(BaseModel):
    delivery_status: Literal["not_started", "done"]


class ClientReplyRequest(BaseModel):
    reply_text: str = Field(..., min_length=1, max_length=5000)


class BriefResponse(BaseModel):
    id: int
    original_text: str
    created_at: str
    items: List[BriefItem]
    questions: List[BriefQuestion]
    deliverables: List[str]  # Confirmed items only
    extraction_mode: Optional[str] = None
    reply_outcome: Optional[Literal["updated", "no_change"]] = None
    reply_audit_location: Optional[Literal["original_text", "version_history"]] = None
