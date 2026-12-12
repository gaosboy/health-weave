import os
from pathlib import Path
import tempfile
from contextlib import contextmanager


def private_directory(path: Path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.chmod(0o700)


def _sync_directory(directory):
    parent = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


def _replace_with_rollback(name, path):
    """Caller holds the writer lock. Keep the old inode until the rename is durable."""
    previous = Path(name + '.previous')
    try:
        os.link(path, previous, follow_symlinks=False)
    except FileNotFoundError:
        previous = None
    try:
        os.replace(name, path)
    except BaseException:
        if previous is not None:
            previous.unlink()
        raise
    try:
        _sync_directory(path.parent)
        if previous is not None:
            previous.unlink()
    except BaseException:
        if previous is None:
            path.unlink()
        else:
            os.replace(previous, path)
        _sync_directory(path.parent)
        raise


def atomic_write(path: Path, content: bytes, *, rollback_on_error=False):
    private_directory(path.parent)
    fd, name = tempfile.mkstemp(prefix='.pending-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if rollback_on_error:
            _replace_with_rollback(name, path)
        else:
            os.replace(name, path)
            _sync_directory(path.parent)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def writer_lock(paths):
    import fcntl
    private_directory(paths.data)
    with (paths.data / 'writer.lock').open('a+b') as stream:
        os.chmod(stream.name, 0o600)
        fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)
