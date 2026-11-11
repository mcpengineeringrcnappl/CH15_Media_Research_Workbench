"""Chapter 15 domain acceptance checks."""
import jsonschema
import pytest
from companion.config import PROFILE, domain
from companion.policy import DomainError


def record_fixture():
    return {**PROFILE["records"][0], "version": 1, "source": "sandbox://fixture", "observed_at": "2026-11-10"}


def test_capabilities_return_distinct_typed_media_results():
    record = record_fixture()
    results = {}
    for descriptor in PROFILE["capabilities"]:
        handler, _ = domain.CAPABILITIES[descriptor["name"]]
        results[descriptor["name"]] = handler(record, descriptor["example_parameters"])
    assert results["server_connection_profiles"].transport == "stdio"
    assert not results["server_connection_profiles"].user_configurable_command
    assert results["session_lifecycle"].scope == "one workflow request"
    assert not results["session_lifecycle"].reuse
    assert len(results["asset_search"].matches) == 1
    assert results["rights_metadata_lookup"].rights_available
    assert len({type(result) for result in results.values()}) == len(PROFILE["capabilities"])


def test_asset_search_and_rights_rules_are_domain_specific():
    record = record_fixture()
    assert not domain.asset_search(record, {"query": "unrelated"}).matches
    assert domain.asset_search(record, {"query": "DOCUMENTARY"}).matches
    assert not domain.rights_metadata_lookup(record, {"date": "2027-01-01", "territory": "US"}).allowed
    assert not domain.rights_metadata_lookup(record, {"date": "2026-11-10", "territory": "APAC"}).allowed


def test_fixed_connection_profile_rejects_unknown_profile():
    with pytest.raises(DomainError, match="Only fixed, approved"):
        domain.server_connection_profiles(record_fixture(), {"profile_id": "arbitrary-command"})


def test_capability_schemas_reject_undeclared_inputs():
    for descriptor in PROFILE["capabilities"]:
        jsonschema.validate(descriptor["example_parameters"], descriptor["parameter_schema"])
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({"untrusted_command": "run anything"}, descriptor["parameter_schema"])


def test_all_domain_entities_and_capabilities_are_declared():
    assert PROFILE["chapter"] == 15
    assert len(PROFILE["entities"]) >= 4
    assert len(PROFILE["capabilities"]) == 4
    jsonschema.validate(PROFILE["records"][0]["data"], PROFILE["record_schema"])
