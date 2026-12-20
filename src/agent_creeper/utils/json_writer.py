import os
import tempfile
from pathlib import Path

from ..schemas import Batch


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
