from datetime import datetime, timezone

import pytest

from models.traceability import (
    CodeQuality, ExecutionEnvironment, GenerationProvenance, ManifestTest, RequirementSet,
    SubmissionManifest, ManifestSUT,
)
from services.traceability_contract import (
    canonical_json_bytes, contract_sha256, python_test_functions,
    format_submission_id, sha256_bytes, validate_manifest_mapping,
)


CODE = "def test_ref_001_motion():\n    assert True\n"


def manifest(**changes):
    code_hash = sha256_bytes(CODE.encode("utf-8"))
    values = dict(
        submission_id=format_submission_id("2026-11-18", 1),
        code_sha256=code_hash,
        requirements_set_version="QCR-2026-11-24",
        contract_sha256=contract_sha256(),
        generation=GenerationProvenance(provider="lm_studio", model="qwen2.5-7b-instruct-1m", model_version="Q4_K_M", generated_at=datetime.now(timezone.utc)),
        code_quality=CodeQuality(),
        tests=[ManifestTest(function="test_ref_001_motion", test_case_id="REF_001", requirements=["QCR-001"])],
        sut=ManifestSUT(sut_id="IFARLAB-QC", version="1.0.0", source_sha256="a" * 64),
    )
    values.update(changes)
    return SubmissionManifest(**values)


def test_complete_requirements_contract_preserves_unmeasurable_requirement():
    result = RequirementSet(requirements_set_version="v1", requirements=[{
        "id": "FR-001", "version": "1.0", "type": "functional", "text": "Move safely", "acceptance": []
    }])
    assert result.requirements[0].acceptance_review_required is True


def test_requirement_ids_are_unique():
    item = {"id": "FR-001", "version": "1", "type": "functional", "text": "x"}
    with pytest.raises(ValueError, match="unique"):
        RequirementSet(requirements_set_version="v1", requirements=[item, item])


def test_qcr_priority_is_required_without_default():
    with pytest.raises(ValueError, match="priority is required"):
        RequirementSet(requirements_set_version="QCR-2026-11-24", requirements=[{
            "id": "QCR-001", "version": "1.0", "type": "functional", "text": "Move"
        }])


def test_canonical_hash_is_order_independent():
    assert canonical_json_bytes({"b": 2, "a": 1}) == canonical_json_bytes({"a": 1, "b": 2})


def test_code_hash_uses_exact_utf8_bytes():
    assert sha256_bytes(CODE.encode("utf-8")) != sha256_bytes((CODE + "\n").encode("utf-8"))


def test_ast_function_mapping_accepts_exact_manifest():
    validate_manifest_mapping(CODE, manifest(), ["QCR-001"], ["REF_001"])
    assert python_test_functions(CODE) == ["test_ref_001_motion"]


def test_ast_function_mapping_rejects_missing_function():
    with pytest.raises(ValueError, match="do not match"):
        validate_manifest_mapping(CODE, manifest(tests=[]), ["QCR-001"], ["REF_001"])


def test_unknown_requirement_reference_is_rejected():
    with pytest.raises(ValueError, match="unknown requirement"):
        validate_manifest_mapping(CODE, manifest(), ["QCR-002"], ["REF_001"])


def test_unknown_test_case_reference_is_rejected():
    with pytest.raises(ValueError, match="unknown test case"):
        validate_manifest_mapping(CODE, manifest(), ["QCR-001"], ["REF_002"])


def test_required_llm_metadata_is_preserved():
    value = manifest()
    assert value.generation.provider == "lm_studio"
    assert value.generation.model == "qwen2.5-7b-instruct-1m"
    assert value.generation.model_version == "Q4_K_M"
    assert value.code_quality.verdict == "not_recorded"


def test_incorrect_contract_hash_is_rejected():
    with pytest.raises(ValueError, match="contract_sha256"):
        validate_manifest_mapping(CODE, manifest(contract_sha256="0" * 64), ["QCR-001"], ["REF_001"])


def test_unclassified_requirement_is_explicit_not_inferred():
    value = RequirementSet(requirements_set_version="v1", requirements=[{
        "id": "REQ-UNKNOWN", "version": "1", "type": "unclassified", "text": "Needs classification"
    }])
    assert value.requirements[0].type.value == "unclassified"


def test_digital_twin_environment_requires_provenance():
    incomplete = ExecutionEnvironment(scope="digital_twin", environment_id="env", digital_twin_id="dt")
    complete = ExecutionEnvironment(scope="digital_twin", environment_id="env", digital_twin_id="dt", registry_reference="registry://dt/1")
    assert incomplete.qualifies_as_digital_twin is False
    assert complete.qualifies_as_digital_twin is True


def test_traceability_unique_indexes_cover_immutable_identities():
    from core.database import TRACEABILITY_UNIQUE_INDEXES

    assert set(TRACEABILITY_UNIQUE_INDEXES) >= {
        "requirement_sets", "traceability_submissions", "ifarlab_result_deliveries",
        "verification_verdicts", "defects", "patches", "rc_reports", "promotions",
    }
    assert TRACEABILITY_UNIQUE_INDEXES["ifarlab_result_deliveries"] == [("payload.run_id", 1)]
