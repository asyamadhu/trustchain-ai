"""Typed records shared across the system."""
from __future__ import annotations

import unicodedata
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class Action(str, Enum):
    ALLOW = "ALLOW"
    STEP_UP = "STEP_UP"
    HOLD = "HOLD"
    ESCALATE = "ESCALATE"


ACTION_ORDER = [Action.ALLOW, Action.STEP_UP, Action.HOLD, Action.ESCALATE]


class EvidenceState(str, Enum):
    NOT_AVAILABLE = "not_available"
    AVAILABLE_NOT_FETCHED = "available_not_fetched"
    FETCHED_REJECTED = "fetched_rejected"
    FETCHED_UNUSED = "fetched_unused"
    USED = "used"


class TrustState(str, Enum):
    TRUSTED = "trusted"
    QUARANTINED = "quarantined"
    RETESTING = "retesting"


class OutcomeState(str, Enum):
    PENDING = "pending"
    MATURED = "matured"
    UNOBSERVABLE = "unobservable"


class SourceSpec(BaseModel):
    id: str
    provider: str = ""
    lineage: str
    se: float = Field(gt=0, lt=1)
    sp: float = Field(gt=0, lt=1)
    strength: float = Field(default=50, gt=0)
    floor_se: float = Field(default=0.3, gt=0, lt=1)
    floor_sp: float = Field(default=0.7, gt=0, lt=1)
    max_age_s: float = Field(default=3600, gt=0)
    cost: float = Field(default=0.0, ge=0)
    threshold: Optional[float] = None


class SourceParams(BaseModel):
    """Beta posteriors for sensitivity and specificity."""
    se_a: float
    se_b: float
    sp_a: float
    sp_b: float

    @property
    def se_mean(self) -> float:
        return self.se_a / (self.se_a + self.se_b)

    @property
    def sp_mean(self) -> float:
        return self.sp_a / (self.sp_a + self.sp_b)


class Evidence(BaseModel):
    source_id: str
    fired: bool
    observed_at: float
    raw_hash: str = ""


def canonical_case_id(raw: str) -> str:
    """One spelling per case: Unicode NFKC, trimmed, case-folded. 'Case-1', ' case-1 ' and 'CASE-1' are the
    same case, so a replay cannot dodge the one-decision-per-case rule by changing spelling.
    Internal whitespace and control characters are refused rather than silently repaired."""
    if not isinstance(raw, str):
        raise ValueError("case_id must be a string")
    cid = unicodedata.normalize("NFKC", raw).strip().casefold()
    if not cid or len(cid) > 120:
        raise ValueError("case_id must be 1-120 characters after trimming")
    if any(ch.isspace() or unicodedata.category(ch).startswith("C") for ch in cid):
        raise ValueError("case_id must not contain whitespace or control characters")
    return cid


class Case(BaseModel):
    case_id: str
    amount: float = Field(ge=0)
    prior: float = Field(gt=0, lt=1)
    created_at: float = 0.0
    features: dict[str, Any] = Field(default_factory=dict)

    @field_validator("case_id")
    @classmethod
    def _canonical(cls, v: str) -> str:
        return canonical_case_id(v)


class Policy(BaseModel):
    version: str
    default_method: str = "C"
    actions: dict[str, dict[str, float]]
    # If the fused evidence strongly disagrees with itself, never act more leniently than min_action.
    # threshold: conflict mass in [0, 1]; min_weight: total |log LR| that must be in play (ignores noise).
    conflict_guard: Optional[dict] = None

    def snapshot(self) -> dict:
        return self.model_dump(mode="json")
