"""Resolve runtime paths independently from the source and current directory."""
from dataclasses import dataclass
from pathlib import Path
from .language.models import HealthError


@dataclass(frozen=True)
class RuntimePaths:
    root: Path
    data: Path
    output: Path

    @classmethod
    def resolve(cls, root=None, *, output_dir=None):
        root = Path(root or Path.home() / '.local/share/health-weave').expanduser().resolve()
        package = Path(__file__).resolve().parent
        if root == package or package in root.parents:
            raise HealthError('INVALID_RUNTIME', 'Runtime state must live outside the source package')
        output = Path(output_dir).expanduser() if output_dir is not None else Path('output')
        output = (output if output.is_absolute() else root / output).resolve()
        if output == package or package in output.parents:
            raise HealthError('INVALID_RUNTIME', 'Output must live outside the source package')
        data = root / 'data'
        if output == data or data in output.parents or output in data.parents:
            raise HealthError('INVALID_RUNTIME', 'Output and data directories must be separate')
        return cls(root, data, output)
