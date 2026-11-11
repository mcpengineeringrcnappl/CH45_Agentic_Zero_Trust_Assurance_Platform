"""Chapter 45 domain acceptance checks."""
import jsonschema
import pytest
from companion.config import PROFILE, domain

def test_chapter_positive_case():
    assert PROFILE["chapter"] == 45
    record = {**PROFILE["records"][0], "version": 1, "source": "sandbox://fixture", "observed_at": "2026-11-10"}
    result = domain.evaluate(record, PROFILE["example_parameters"])
    assert result["allowed"], result
    assert result["summary"] and result["facts"]

def test_chapter_negative_case_or_strict_parameters():
    record = {**PROFILE["records"][0], "version": 1, "source": "sandbox://fixture", "observed_at": "2026-11-10"}
    if PROFILE["denied_parameters"] is not None:
        assert not domain.evaluate(record, PROFILE["denied_parameters"])["allowed"]
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"unexpected_authority": True}, PROFILE["parameter_schema"])

def test_all_domain_entities_and_capabilities_are_declared():
    assert len(PROFILE["entities"]) >= 4
    assert len(PROFILE["capabilities"]) >= 4
    jsonschema.validate(PROFILE["records"][0]["data"], PROFILE["record_schema"])
