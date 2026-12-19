import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root.resolve()
        for folder in ("raw", "facts", "parsed", "chroma", "cache"):
            self.resolve(folder).mkdir(parents=True, exist_ok=True)

    def resolve(self, relative: str) -> Path:
        path = Path(relative)
        if path.is_absolute() or path.drive or ".." in path.parts or "\\" in relative or ":" in relative:
            raise ValueError("Invalid storage path")
        result = (self.root / path).resolve()
        if not result.is_relative_to(self.root):
            raise ValueError("Invalid storage path")
        return result

    def write_bytes(self, relative: str, data: bytes) -> str:
        target = self.resolve(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and target.read_bytes() == data:
            return relative
        temporary = None
        try:
            with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return relative

    def write_json(self, relative: str, value: Any) -> str:
        payload = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
        return self.write_bytes(relative, payload)

    def read_bytes(self, relative: str) -> bytes:
        return self.resolve(relative).read_bytes()

    def read_json(self, relative: str) -> Any:
        return json.loads(self.read_bytes(relative))

    def exists(self, relative: str) -> bool:
        return self.resolve(relative).is_file()
