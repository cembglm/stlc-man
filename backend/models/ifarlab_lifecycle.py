"""Strict records for the ASRLab side of the IFARLAB verification lifecycle."""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator


SHA256 = r"^[a-f0-9]{64}$"


class SUTReference(BaseModel):
    sut_id: str = Field(..., min_length=1)
    version: str = Field(..., pattern=r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$")
    commit: Optional[str] = None
    source_sha256: str = Field(..., pattern=SHA256)


class SUTRelease(SUTReference):
    schema_version: Literal["1.0"] = "1.0"
    requirements_set_version: str = Field(..., min_length=1)
    build: Dict[str, Any] = Field(default_factory=dict)
    previous_version: Optional[str] = None
    fixes: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_defect_ids(self):
        invalid = [item for item in self.fixes if not __import__("re").fullmatch(r"D-[0-9]{4}-[0-9]{4}", item)]
        if invalid:
            raise ValueError("invalid defect identifiers in fixes: " + ", ".join(invalid))
        return self


class ApprovalDecision(str, Enum):
    APPROVED = "approved"
    REJECTED = "rejected"


class HumanApproval(BaseModel):
    approved_by: str = Field(..., min_length=1)
    approved_at: datetime
    decision: ApprovalDecision


class DefectRecord(BaseModel):
    defect_id: str = Field(..., pattern=r"^D-[0-9]{4}-[0-9]{4}$")
    sut_version: str
    requirement_id: str = Field(..., pattern=r"^QCR-[0-9]{3}$")
    test_case_id: str = Field(..., pattern=r"^[A-Z][A-Z0-9_]*_[0-9]{3}$")
    run_id: str = Field(..., pattern=r"^R-[0-9]{8}-[0-9]{4}$")
    scenario_id: Optional[str] = Field(None, pattern=r"^SC-[0-9]{3}$")
    fail_cause: Literal["sut"] = "sut"
    severity: Literal["untriaged", "low", "medium", "high", "critical"]
    symptom: str = Field(..., min_length=1)
    evidence: List[Dict[str, Any]] = Field(default_factory=list)
    proposed_patch: Optional[str] = None
    status: str = "open"


class PatchRecord(BaseModel):
    patch_id: str = Field(..., pattern=r"^P-[0-9]{4}-[0-9]{4}$")
    defect_id: str = Field(..., pattern=r"^D-[0-9]{4}-[0-9]{4}$")
    sut_version: str
    change_summary: str = Field(..., min_length=1)
    diff_sha256: str = Field(..., pattern=SHA256)
    approval: Optional[HumanApproval] = None
    applied_in_version: Optional[str] = None


class CriterionResult(BaseModel):
    satisfied: bool
    value: Any = None
    evidence: List[str] = Field(default_factory=list)


class RCReport(BaseModel):
    rc_id: str = Field(..., pattern=r"^RC-[0-9]+\.[0-9]+\.[0-9]+-[0-9]+$")
    sut_version: str
    exit_criteria: Dict[str, CriterionResult]
    requirement_verdicts: Dict[str, str]
    evidence_references: List[str] = Field(default_factory=list)
    closed_defects: List[str] = Field(default_factory=list)
    twin_fidelity_reference: Optional[str] = None
    source: Literal["database_snapshot", "external_import"] = "external_import"
    eligible: bool = False

    @model_validator(mode="after")
    def calculate_eligibility(self):
        # A report must exist even when the simulation-stage candidate is blocked.
        # Physical-cell fidelity is explicitly out of scope and therefore cannot pass.
        self.eligible = bool(
            self.exit_criteria
            and all(result.satisfied for result in self.exit_criteria.values())
            and self.twin_fidelity_reference
        )
        return self


class RCBuildRequest(BaseModel):
    rc_id: str = Field(..., pattern=r"^RC-[0-9]+\.[0-9]+\.[0-9]+-[0-9]+$")
    sut_version: str = Field(..., min_length=1)
    requirements_set_version: str = Field(..., min_length=1)
    mutation_score_threshold: float = Field(80.0, ge=0, le=100)
    twin_fidelity_reference: Optional[str] = None


class PromotionRecord(BaseModel):
    promotion_id: str = Field(..., pattern=r"^PRM-[0-9]{4}-[0-9]{4}$")
    rc_id: str = Field(..., pattern=r"^RC-[0-9]+\.[0-9]+\.[0-9]+-[0-9]+$")
    rc_report_sha256: str = Field(..., pattern=SHA256)
    approval: HumanApproval
    target_cell: str = Field(..., min_length=1)

    @model_validator(mode="after")
    def approval_required(self):
        if self.approval.decision != ApprovalDecision.APPROVED:
            raise ValueError("promotion requires an explicit approved decision")
        return self


class ReviewDecision(BaseModel):
    review_id: str = Field(..., pattern=r"^REV-[A-Za-z0-9-]+$")
    decision_id: str = Field(..., pattern=r"^RVD-[A-Za-z0-9-]+$")
    reviewer: str = Field(..., min_length=1)
    decided_at: datetime
    decision: Literal["accept_ifarlab", "accept_asrlab", "inconclusive"]
    authoritative_verdict: Literal["PASS", "FAIL", "INCONCLUSIVE"]
    rationale: str = Field(..., min_length=1)
    supersedes_verdict_id: str = Field(..., min_length=1)


class MutantBaseVersion(BaseModel):
    sut_id: str = Field(..., pattern=r"^[A-Z][A-Z0-9]*(-[A-Z0-9]+)*$")
    version: str = Field(..., pattern=r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z.-]+)?$")
    source_sha256: str = Field(..., pattern=SHA256)
    model_config = {"extra": "forbid"}


class MutantDiff(BaseModel):
    format: Literal["unified"] = "unified"
    text: str = Field(..., min_length=1)
    sha256: str = Field(..., pattern=SHA256)
    model_config = {"extra": "forbid"}


class MutantRequest(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    mutant_id: str = Field(..., pattern=r"^M-[0-9]{4}-[0-9]{4}$")
    base_version: MutantBaseVersion
    mutation_type: str = Field(..., pattern=r"^[a-z][a-z0-9_]*$")
    description: Optional[str] = None
    diff: MutantDiff
    test_case_ids: List[str] = Field(..., min_length=1)
    selection: Dict[str, Any]
    requested_at: Optional[str] = Field(None, min_length=10)
    requested_by: Optional[str] = None
    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def validate_test_case_ids(self):
        import re
        invalid = [item for item in self.test_case_ids if not re.fullmatch(r"^[A-Z][A-Z0-9_]*_[0-9]{3}$", item)]
        if invalid:
            raise ValueError("invalid test case identifiers: " + ", ".join(invalid))
        if not self.selection.get("method") or "seed" not in self.selection:
            raise ValueError("selection requires method and seed")
        if len(set(self.test_case_ids)) != len(self.test_case_ids):
            raise ValueError("test_case_ids must be unique")
        if __import__("hashlib").sha256(self.diff.text.encode("utf-8")).hexdigest() != self.diff.sha256:
            raise ValueError("diff.sha256 does not match diff.text")
        return self


class MutantRun(BaseModel):
    run_id: str = Field(..., pattern=r"^R-[0-9]{8}-[0-9]{4}$")
    test_case_id: str = Field(..., pattern=r"^[A-Z][A-Z0-9]*_[0-9]{3}$")
    verdict: Optional[Literal["PASS", "FAIL", "INCONCLUSIVE"]] = None
    fail_cause: Optional[Literal["sut", "test_artifact", "infrastructure"]] = None
    reason: Optional[str] = None
    model_config = {"extra": "forbid"}


class MutantNotRun(BaseModel):
    test_case_id: str = Field(..., pattern=r"^[A-Z][A-Z0-9]*_[0-9]{3}$")
    reason: str
    model_config = {"extra": "forbid"}


class MutantResult(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    mutant_id: str = Field(..., pattern=r"^M-[0-9]{4}-[0-9]{4}$")
    sut: MutantBaseVersion
    base_version: str = Field(..., pattern=r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z.-]+)?$")
    request_sha256: Optional[str] = Field(None, pattern=SHA256)
    outcome: Literal["killed", "survived", "inconclusive"]
    killed_by: List[str] = Field(default_factory=list)
    run_ids: List[str] = Field(default_factory=list)
    runs: List[MutantRun] = Field(default_factory=list)
    not_run: List[MutantNotRun] = Field(default_factory=list)
    decided_at: Optional[str] = Field(None, min_length=10)
    engine_version: Optional[str] = None
    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def validate_outcome_evidence(self):
        if self.outcome == "killed" and not self.killed_by:
            raise ValueError("killed mutant results require killed_by")
        if any(run_id not in self.run_ids for run_id in self.killed_by):
            raise ValueError("killed_by must be a subset of run_ids")
        return self


TEST_CASE_PREFIXES = {
    "MOTION": "motion and reachability",
    "REF": "reference and golden-run behavior",
}
