#!/usr/bin/env python3
"""Build a versioned, self-contained Health Weave Agent Skill."""
import argparse
from email.parser import Parser
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from string import Template
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[2]
SUPPORT = Path(__file__).resolve().parent


def package_skill(wheel, output_dir):
    wheel, output_dir = Path(wheel), Path(output_dir)
    version = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']['version']
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+-]*', version):
        raise ValueError('Version must be safe for an artifact filename')
    with zipfile.ZipFile(wheel) as archive:
        metadata_files = [name for name in archive.namelist() if name.endswith('.dist-info/METADATA')]
        if len(metadata_files) != 1:
            raise ValueError('Expected one wheel distribution')
        metadata = Parser().parsestr(archive.read(metadata_files[0]).decode())
        if metadata['Name'] != 'health-weave' or metadata['Version'] != version:
            raise ValueError('Wheel distribution and version must match pyproject.toml')
    skill = Template((SUPPORT / 'SKILL.md.template').read_text()).substitute(version=version)
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f'health-weave-{version}.skill.zip'
    with tempfile.TemporaryDirectory(prefix='.skill-', dir=output_dir) as tmp:
        staging = Path(tmp) / target.name
        with zipfile.ZipFile(staging, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('health-weave/SKILL.md', skill)
            archive.write(SUPPORT / 'install.py', 'health-weave/scripts/install.py')
            archive.write(wheel, 'health-weave/assets/' + wheel.name)
        staging.replace(target)
    return target


def build(output_dir):
    # Build from tracked source only, never a checkout's runtime or build residue.
    with tempfile.TemporaryDirectory(prefix='health-weave-skill-') as tmp:
        source = Path(tmp) / 'source'
        source.mkdir()
        files = subprocess.check_output(['git', 'ls-files', '-z', '--', 'core', 'resources', 'setup.py', 'pyproject.toml', 'LICENSE'], cwd=ROOT).decode().split('\0')
        for name in filter(None, files):
            original = ROOT / name
            if original.is_symlink():
                raise ValueError('Release source must not contain symlinks')
            destination = source / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original, destination)
        wheels = Path(tmp) / 'wheels'
        subprocess.run([sys.executable, '-m', 'pip', '--disable-pip-version-check', 'wheel', '--no-deps', '--wheel-dir', str(wheels), str(source)], check=True)
        wheel, = wheels.glob('*.whl')
        return package_skill(wheel, output_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'dist')
    args = parser.parse_args()
    print(build(args.output_dir.resolve()))


if __name__ == '__main__':
    main()
