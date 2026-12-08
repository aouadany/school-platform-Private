"""Where content packages live (group 5). The rest of the code only knows the ``ContentStore`` interface; today the one
backend is a local folder (``CONTENT_STORE_DIR``, default ``.local/content-store``, git-ignored and never committed).
An S3-compatible backend (SeaweedFS) is added for the online server without changing any caller.

Keys are plain forward-slash paths such as ``staging/<id>/files/index.html`` or ``courses/<course>/v1/files/index.html``.
A key may never contain ``..``, a backslash, a NUL, a drive letter or start with ``/``: the store refuses it, whatever the
caller did before. Files are written whole (a half-written file is never visible under its key) and a folder of files
moves in one step, so a package is either completely stored or not there."""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Protocol

_BAD = re.compile(r"(^/|\\|\x00|(^|/)\.\.(/|$)|^[A-Za-z]:)")


class StoreError(Exception):
    pass


class ContentStore(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def put_file(self, key: str, source: str) -> None: ...
    def get(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def list(self, prefix: str) -> list[str]: ...
    def move_prefix(self, src: str, dst: str) -> None: ...
    def delete_prefix(self, prefix: str) -> None: ...
    def age_seconds(self, key: str) -> float: ...


class LocalContentStore:
    def __init__(self, root: str | os.PathLike) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not key or _BAD.search(key):
            raise StoreError("bad storage key")
        p = (self.root / key).resolve()
        if self.root not in p.parents and p != self.root:
            raise StoreError("bad storage key")
        return p

    def put(self, key: str, data: bytes) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".part-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, p)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def put_file(self, key: str, source: str) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".part-")
        os.close(fd)
        try:
            shutil.copyfile(source, tmp)
            os.replace(tmp, p)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    def list(self, prefix: str) -> list[str]:
        base = self._path(prefix.rstrip("/"))
        if not base.is_dir():
            return []
        return sorted(str(p.relative_to(self.root)).replace(os.sep, "/") for p in base.rglob("*") if p.is_file() and not p.name.startswith(".part-"))

    def move_prefix(self, src: str, dst: str) -> None:
        """Move a whole folder to a place that does not exist yet (one rename: all or nothing)."""
        s, d = self._path(src.rstrip("/")), self._path(dst.rstrip("/"))
        if not s.is_dir():
            raise StoreError("nothing to move")
        if d.exists():
            raise StoreError("destination exists")
        d.parent.mkdir(parents=True, exist_ok=True)
        os.replace(s, d)

    def delete_prefix(self, prefix: str) -> None:
        p = self._path(prefix.rstrip("/"))
        if p == self.root:
            raise StoreError("refusing to delete the whole store")
        shutil.rmtree(p, ignore_errors=True)

    def age_seconds(self, key: str) -> float:
        import time
        return time.time() - self._path(key).stat().st_mtime


_store: ContentStore | None = None


def get_store() -> ContentStore:
    global _store
    if _store is None:
        _store = LocalContentStore(os.environ.get("CONTENT_STORE_DIR") or "/app/.local/content-store")
    return _store
