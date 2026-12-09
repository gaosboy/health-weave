"""Committed, immutable channel revision references passed from Link to Engine."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ChannelRevision:
    account_id: str
    connection_id: str
    resource: str
    upstream_id: str
    revision_id: int
    revision: int
    payload: dict
    archive_id: str
    payload_hash: str
    acquisition_sequence: int
