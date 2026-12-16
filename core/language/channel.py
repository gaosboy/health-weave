"""Committed, immutable channel revision references passed from Link to Engine."""
from dataclasses import dataclass
import json
from uuid import NAMESPACE_URL, uuid5


def entity_id(owner, channel_record_id, child_key):
    identity = json.dumps([owner, channel_record_id, child_key], separators=(',', ':'))
    return str(uuid5(NAMESPACE_URL, 'health-weave/entity/' + identity))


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

    @property
    def channel_record_id(self) -> str:
        identity = (self.account_id, self.connection_id, self.resource, self.upstream_id)
        return str(uuid5(NAMESPACE_URL, 'health-weave/channel/' + json.dumps(identity)))
