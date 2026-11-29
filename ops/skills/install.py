#!/usr/bin/env python3
"""Install the bundled application into one reusable user runtime."""
import argparse
from email.parser import Parser
import json
from pathlib import Path
import subprocess
import sys
import venv
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', type=Path, default=Path.home() / '.health-weave/runtime')
    args = parser.parse_args()
    if sys.version_info < (3, 11) or sys.platform not in ('darwin', 'linux'):
        parser.error('Python 3.11+ on macOS/Linux is required')
    assets = Path(__file__).resolve().parents[1] / 'assets'
    wheels = list(assets.glob('*.whl'))
    if len(wheels) != 1:
        parser.error('Expected exactly one bundled application wheel')
    wheel = wheels[0]
    with zipfile.ZipFile(wheel) as archive:
        files = [name for name in archive.namelist() if name.endswith('.dist-info/METADATA')]
        if len(files) != 1:
            parser.error('Expected one application distribution')
        metadata = Parser().parsestr(archive.read(files[0]).decode())
        if metadata['Name'] != 'health-weave':
            parser.error('Bundled wheel must contain health-weave')
    prefix = args.prefix.expanduser().resolve()
    python = prefix / 'bin/python'
    if not python.exists():
        if prefix.exists() and any(prefix.iterdir()):
            parser.error('Runtime path is nonempty and is not a Python environment')
        venv.EnvBuilder(with_pip=True).create(prefix)
    subprocess.run([str(python), '-m', 'pip', '--disable-pip-version-check', 'install', '--upgrade', str(wheel)], check=True, stdout=sys.stderr)
    print(json.dumps({'version': metadata['Version'], 'python': str(python),
                      'command': str(prefix / 'bin/health-weave'),
                      'runtime_dir': str(Path.home() / '.health-weave/record')}))


if __name__ == '__main__':
    main()
