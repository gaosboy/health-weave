import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from ...infrastructure.files import atomic_write, private_directory, writer_lock
from ...language.models import HealthError, document, safe_id


def publish(paths, ops, analysis, content, renderer_id, renderer_version):
    safe_id(analysis.account_id)
    safe_id(renderer_id)
    metadata = {'analysis': document(analysis), 'renderer_id': renderer_id, 'renderer_version': renderer_version}
    cache_key = hashlib.sha256(json.dumps(metadata, sort_keys=True).encode()).hexdigest()
    root = paths.output.resolve()
    directory = root / analysis.account_id / 'reports'
    if not directory.resolve().is_relative_to(root):
        raise HealthError('OUTPUT_SCOPE', 'Output path escapes the configured output directory')
    target = directory / cache_key
    with writer_lock(paths):
        current = ops.health.query(account_id=analysis.account_id)
        if (current.data_revision, current.coverage_revision) != (analysis.data_revision, analysis.coverage_revision):
            raise HealthError('SNAPSHOT_EXPIRED', 'Data changed during analysis; run again')
        private_directory(directory)
        if target.is_symlink():
            raise HealthError('OUTPUT_SCOPE', 'An output symlink is not an artifact directory')
        manifest_file, report_file = target / 'manifest.json', target / 'report.html'
        if manifest_file.is_file() and report_file.is_file():
            try:
                manifest = json.loads(manifest_file.read_text())
                if manifest['metadata'] == metadata and manifest['report_sha256'] == hashlib.sha256(report_file.read_bytes()).hexdigest():
                    return {'analysis': document(analysis), 'path': str(report_file), 'manifest_path': str(manifest_file), 'cached': True}
            except (ValueError, KeyError, OSError):
                pass
        staging = None
        try:
            staging = Path(tempfile.mkdtemp(prefix='.pending-', dir=directory))
            atomic_write(staging / 'report.html', content)
            manifest = {'metadata': metadata, 'report_sha256': hashlib.sha256(content).hexdigest()}
            atomic_write(staging / 'manifest.json', json.dumps(manifest, sort_keys=True, indent=2).encode())
            if target.exists():
                shutil.rmtree(target)
            os.replace(staging, target)
            parent = os.open(directory, os.O_RDONLY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        except OSError:
            raise HealthError('OUTPUT_UNAVAILABLE', 'Output could not be published', retryable=True) from None
        finally:
            if staging is not None and staging.exists():
                shutil.rmtree(staging)
        return {'analysis': document(analysis), 'path': str(report_file), 'manifest_path': str(manifest_file), 'cached': False}
