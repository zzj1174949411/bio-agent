"""Publish a verified download under its original name without overwriting files."""

import os
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from bioagent.geo.download import GeoDownloadError


def export_file(source: Path, directory: Path, filename: str, expected_sha256: str) -> Path:
    # The directory comes from trusted user intent, never a model tool argument.
    if (not filename or filename in {".", ".."} or "\x00" in str(directory)
            or any(char in filename for char in '/\\:\x00')
            or any(part == ".." for part in directory.parts)):
        raise GeoDownloadError("DOWNLOAD_PATH_REJECTED")
    directory = directory.absolute()
    for parent in (directory, *directory.parents):
        if parent.is_symlink() or parent.is_junction():
            raise GeoDownloadError("DOWNLOAD_PATH_REJECTED")
    directory.mkdir(parents=True, exist_ok=True)
    directory = directory.resolve(strict=True)
    target = directory / filename
    if target.is_symlink() or target.is_junction():
        raise GeoDownloadError("DOWNLOAD_PATH_REJECTED")
    if os.path.lexists(target):
        if target.is_file() and _digest(target) == expected_sha256:
            return target
        raise GeoDownloadError("DOWNLOAD_TARGET_EXISTS")
    temporary = directory / f".{uuid4().hex}.part"
    try:
        digest = sha256()
        with source.open("rb") as incoming, temporary.open("xb") as outgoing:
            for block in iter(lambda: incoming.read(1024 * 1024), b""):
                outgoing.write(block)
                digest.update(block)
            outgoing.flush()
            os.fsync(outgoing.fileno())
        if digest.hexdigest() != expected_sha256:
            raise GeoDownloadError("SOURCE_CHANGED")
        try:
            os.link(temporary, target)
        except FileExistsError as error:
            raise GeoDownloadError("DOWNLOAD_TARGET_EXISTS") from error
        return target
    finally:
        temporary.unlink(missing_ok=True)


def _digest(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
