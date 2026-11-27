"""Remember configured output roots so cleanup survives configuration changes."""
import json
from ..config import RuntimePaths
from ..language.models import HealthError
from .files import atomic_write


def output_roots(paths):
    path = paths.data / 'output-roots.json'
    try:
        entries = json.loads(path.read_text()) if path.exists() else []
        if not isinstance(entries, list) or any(not isinstance(entry, str) for entry in entries):
            raise ValueError()
        roots = {RuntimePaths.resolve(paths.root, output_dir=entry).output for entry in entries}
    except (ValueError, OSError):
        raise HealthError('OUTPUT_INDEX_UNAVAILABLE', 'Restore the output directory index before cleanup') from None
    roots.add(paths.output)
    return sorted(roots)


def remember_output_root(paths):
    # Caller holds the runtime writer lock.
    atomic_write(paths.data / 'output-roots.json', json.dumps([str(root) for root in output_roots(paths)]).encode())
