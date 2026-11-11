"""Typed, read-only media research capabilities for synthetic fixtures."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from companion.policy import DomainError


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MediaData(Contract):
    asset: str
    rights_start: date
    rights_end: date
    territories: list[str]


class CapabilityResult(Contract):
    source: str
    observed_at: str
    limitation: str = "Synthetic media metadata only; no external media or licensing system is queried."


class ConnectionProfileResult(CapabilityResult):
    summary: str
    profile_id: str
    transport: str
    endpoint_scope: str
    approved: bool
    user_configurable_command: bool


class SessionLifecycleResult(CapabilityResult):
    summary: str
    owner: str
    scope: str
    reuse: bool
    cancellation_owner: str
    credential_storage: str


class AssetSearchHit(Contract):
    record_id: str
    title: str
    asset: str
    territories: list[str]


class AssetSearchResult(CapabilityResult):
    summary: str
    query: str
    matches: list[AssetSearchHit]


class RightsMetadataResult(CapabilityResult):
    summary: str
    asset: str
    territory: str
    requested_date: date
    rights_start: date
    rights_end: date
    rights_available: bool
    allowed: bool


def validated_data(record):
    try:
        return MediaData.model_validate(record["data"])
    except (KeyError, ValidationError) as error:
        raise DomainError("invalid_media_metadata", "Media metadata failed its typed contract.", 502) from error


def server_connection_profiles(record, parameters):
    profile_id = parameters.get("profile_id", "primary")
    if profile_id not in {"primary", *PROFILE_SERVERS}:
        raise DomainError("unknown_connection_profile", "Only fixed, approved local connection profiles are available.", 404)
    return ConnectionProfileResult(
        summary="Returned a fixed local MCP connection profile; arbitrary commands and endpoints are not accepted.",
        profile_id=profile_id, transport="stdio", endpoint_scope="chapter-local process", approved=True,
        user_configurable_command=False, source=record["source"], observed_at=record["observed_at"])


def session_lifecycle(record, parameters):
    return SessionLifecycleResult(
        summary="MCP client sessions are request-scoped and closed by the trusted host after completion.",
        owner="trusted host", scope="one workflow request", reuse=False,
        cancellation_owner="trusted host request lifecycle", credential_storage="server environment only",
        source=record["source"], observed_at=record["observed_at"])


def asset_search(record, parameters):
    data = validated_data(record)
    query = parameters.get("query", "").strip().casefold()
    matches = [] if query and query not in data.asset.casefold() and query not in record["title"].casefold() else [
        AssetSearchHit(record_id=record["id"], title=record["title"], asset=data.asset, territories=data.territories)
    ]
    return AssetSearchResult(summary=f"Found {len(matches)} authorized synthetic media asset(s) in the selected record.",
                             query=query, matches=matches, source=record["source"], observed_at=record["observed_at"])


def rights_metadata_lookup(record, parameters):
    data = validated_data(record)
    try:
        requested_date = date.fromisoformat(parameters.get("date", "2026-11-10"))
    except ValueError as error:
        raise DomainError("validation", "Rights lookup date must be a real ISO calendar date.", 422) from error
    territory = parameters.get("territory", "US")
    available = data.rights_start <= requested_date <= data.rights_end and territory in data.territories
    return RightsMetadataResult(
        summary="Rights window evaluated from synthetic metadata; availability is not licensing permission.",
        asset=data.asset, territory=territory, requested_date=requested_date,
        rights_start=data.rights_start, rights_end=data.rights_end,
        rights_available=available, allowed=available,
        source=record["source"], observed_at=record["observed_at"])


PROFILE_SERVERS = ("primary",)
CAPABILITIES = {
    "server_connection_profiles": (server_connection_profiles, ConnectionProfileResult),
    "session_lifecycle": (session_lifecycle, SessionLifecycleResult),
    "asset_search": (asset_search, AssetSearchResult),
    "rights_metadata_lookup": (rights_metadata_lookup, RightsMetadataResult),
}


def evaluate_capability(record, capability, parameters):
    if capability not in CAPABILITIES:
        raise DomainError("unknown_capability", "Unknown media research capability.", 404)
    handler, _ = CAPABILITIES[capability]
    output = handler(record, parameters)
    return {"allowed": getattr(output, "allowed", True), "summary": output.summary,
            "facts": output.model_dump(mode="json"), "proposed_patch": {}}


def evaluate(record, parameters):
    return evaluate_capability(record, "rights_metadata_lookup", parameters)
