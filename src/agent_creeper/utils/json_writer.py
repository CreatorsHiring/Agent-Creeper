import os
import tempfile
from datetime import datetime
from itertools import count
from pathlib import Path

from ..schemas import Batch


def output_path(override: str | None) -> Path:
    """Reserve one local-time filename per batch, including concurrent starts."""
    if override is not None:
        return Path(override).resolve()
    directory = Path("output").resolve()
    directory.mkdir(parents=True, exist_ok=True)
    stem = datetime.now().strftime("company_data_%Y%m%d_%H%M%S")
    for index in count():
        suffix = f"_{index}" if index else ""
        path = directory / f"{stem}{suffix}.json"
        try:
            path.touch(exist_ok=False)
        except FileExistsError:
            continue
        return path


def write(path: Path, batch: Batch):
    data = Batch.model_validate_json(batch.model_dump_json()).model_dump_json(indent=2)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(data + "\n", encoding="utf8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
