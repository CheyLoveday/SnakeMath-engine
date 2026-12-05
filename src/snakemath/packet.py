"""Read selected local inputs and atomically materialize a deterministic research ZIP."""

from __future__ import annotations

import io
import os
import stat
import tempfile
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath
from typing import Iterable, Mapping

from .core.wire import digest, encode, natural, sha256


def relative_path(name: object) -> str:
    if not isinstance(name, str) or not name or not name.isprintable() or "\\" in name:
        raise ValueError("invalid relative path")
    parts = name.split("/")
    if any(p in ("", ".", "..") for p in parts) or PurePosixPath(name).is_absolute():
        raise ValueError(f"invalid relative path: {name}")
    return name


def portable(name: str) -> str:
    relative_path(name)
    if (
        ":" in name
        or unicodedata.normalize("NFC", name) != name
        or any(
            p.casefold() == ".git"
            or p.startswith(".snakemath-publish-")
            or p.endswith((".", " "))
            for p in name.split("/")
        )
    ):
        raise ValueError(f"unsafe packet path: {name}")
    return name


def _staging_prefix(name: str) -> str:
    return ".snakemath-publish-" + sha256(name.encode("utf-8")) + "-"


def _publication_links(fd: int, directory: int, name: str) -> bool:
    info = os.fstat(fd)
    if info.st_nlink == 1:
        return True
    if info.st_nlink != 2:
        return False
    # A writer may have exited after publishing but before removing its staging name.
    # Both links must be accounted for inside this held directory.
    for entry in os.listdir(directory):
        if entry.startswith(_staging_prefix(name)):
            try:
                other = os.stat(entry, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if os.path.samestat(info, other):
                return True
    return os.fstat(fd).st_nlink == 1


def read_local(root: Path, name: str) -> bytes:
    """Hold the selected root and reject aliases inside it, including special files."""
    parts = portable(name).split("/")
    directory_flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    directory = os.open(root, directory_flags)
    try:
        for part in parts[:-1]:
            child = os.open(part, directory_flags, dir_fd=directory)
            os.close(directory)
            directory = child
        fd = os.open(
            parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or not _publication_links(
                fd, directory, parts[-1]
            ):
                raise ValueError(f"expected a regular, unaliased file: {name}")
            return stream.read()
    finally:
        os.close(directory)


def publish_new(path: Path, data: bytes, *, sync_directory: bool = False) -> None:
    """Exclusive publication in the destination directory. Exact repeats are idempotent."""
    parent = path.parent.resolve(strict=True)
    portable(path.name)
    with tempfile.NamedTemporaryFile(
        dir=parent, prefix=_staging_prefix(path.name)
    ) as staging:
        staging.write(data)
        staging.flush()
        os.fsync(staging.fileno())
        try:
            os.link(staging.name, parent / path.name)
        except FileExistsError:
            if read_local(parent, path.name) != data:
                raise ValueError(
                    f"destination already contains different content: {path}"
                )
        if sync_directory:
            directory = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)


def member_bytes(
    root: Path, members: Mapping[str, tuple[int, str]]
) -> dict[str, bytes]:
    check_names(members)
    return {
        name: checked_member(root, name, size, expected)
        for name, (size, expected) in sorted(members.items())
    }


def check_names(
    names: Iterable[str], reserved: tuple[str, ...] = ("packet.json",)
) -> None:
    entries = {name.casefold(): (name, True) for name in reserved}
    for path in sorted(names):
        name = portable(path)
        parts = name.split("/")
        for i in range(1, len(parts) + 1):
            prefix = "/".join(parts[:i])
            entry = (prefix, i == len(parts))
            old = entries.setdefault(prefix.casefold(), entry)
            if old != entry or prefix.casefold() in reserved:
                raise ValueError(f"duplicate or reserved packet path: {name}")


def checked_member(root: Path, name: str, size: int, expected: str) -> bytes:
    raw = read_local(root, name)
    if len(raw) != natural(size) or sha256(raw) != digest(expected):
        raise ValueError(f"packet member differs from selection: {name}")
    return raw


def archive(
    campaign: str, selection: str, contents: Mapping[str, bytes], *, version: int = 1
) -> bytes:
    manifest = {
        "schema": f"snakemath/packet-v{version}",
        "campaign": campaign,
        "campaign_sha256": selection,
        "scope": "LOCAL_RESEARCH_ONLY",
        "owner_acceptance": "NOT_REQUESTED",
        "members": {
            k: {"bytes": len(v), "sha256": sha256(v)} for k, v in contents.items()
        },
    }
    return zip_bytes({**contents, "packet.json": encode(manifest)})


def zip_bytes(contents: Mapping[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as output:
        for name, raw in sorted(contents.items()):
            item = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (stat.S_IFREG | 0o644) << 16
            output.writestr(item, raw)
    return buffer.getvalue()
