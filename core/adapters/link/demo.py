"""Synthetic observation source. No OAuth, credentials or network requests."""
from dataclasses import asdict
from datetime import datetime, timedelta
import json
from ...infrastructure.files import atomic_write
from ...language.health.observation import Observation
from ...language.models import Candidate, HealthError, safe_id


class DemoLink:
    contract_version = '1'
    version = '1'
    synthetic = True

    def __init__(self, paths, archive, *, source='demo'):
        self.paths, self.archive, self.source = paths, archive, safe_id(source)

    def describe(self):
        return {'source': self.source, 'version': self.version, 'synthetic': True,
                'entities': ['observation'], 'range': True, 'oauth': False,
                'incremental': False, 'webhook': False}

    def bind(self, connection):
        path = self.paths.data / 'providers' / self.source / 'accounts.json'
        accounts = json.loads(path.read_text()) if path.exists() else {}
        existing = accounts.get(connection.adapter_account_ref)
        if existing and (existing['account_id'], existing['connection_id']) != (connection.account_id, connection.connection_id):
            raise HealthError('ACCOUNT_ALREADY_BOUND', 'Synthetic source account is already bound')
        accounts[connection.adapter_account_ref] = asdict(connection)
        atomic_write(path, json.dumps(accounts, sort_keys=True).encode())

    def fetch(self, connection, window):
        date = datetime.fromisoformat(window.start.replace('Z', '+00:00'))
        end = datetime.fromisoformat(window.end.replace('Z', '+00:00'))
        if end - date > timedelta(days=31):
            raise HealthError('RANGE_TOO_LARGE', 'Demo windows are limited to 31 days')
        midnight = date.replace(hour=0, minute=0, second=0, microsecond=0)
        date = midnight if date == midnight else midnight + timedelta(days=1)
        while date < end:
            item = {'id': 'hr-' + date.isoformat(), 'revision': 1,
                    'metric_id': 'resting_heart_rate', 'value': 60 + ((date.day - 1) % 3) * 10 + (5 if self.source == 'demo-secondary' else 0),
                    'unit': 'bpm', 'method': 'synthetic', 'start': date.isoformat()}
            yield self.archive.write(connection, json.dumps({'records': [item]}, sort_keys=True).encode())
            date += timedelta(days=1)

    def normalize(self, connection, batch):
        try:
            raw = json.loads(self.archive.read(batch, connection))
            result = []
            for item in raw['records']:
                deleted = item.get('deleted', False)
                if not isinstance(deleted, bool):
                    raise ValueError()
                observation = None if deleted else Observation(item['metric_id'], item['value'], item['unit'], item['method'], item['start'], item.get('end'))
                result.append(Candidate(connection.account_id, connection.connection_id, self.source, item['id'], observation, batch, item['revision'], self.version, deleted))
            return tuple(result)
        except (KeyError, TypeError, ValueError):
            raise HealthError('MAPPING_FAILED', 'Synthetic response does not satisfy the source contract') from None
