from __future__ import annotations

import base64
import hashlib
import mimetypes
import os
import zipfile
from pathlib import Path, PurePosixPath

from mcp.server.fastmcp import FastMCP, Image
from mcp.types import BlobResourceContents, EmbeddedResource, ToolAnnotations

ROOT = Path(os.environ.get("CHATGPT_INBOX_ROOT", "/data")).resolve()
MAX_BLOB = int(os.environ.get("CHATGPT_MAX_BLOB_BYTES", 64 * 1024 * 1024))
MAX_TEXT_CHUNK = int(os.environ.get("CHATGPT_MAX_TEXT_CHUNK_BYTES", 8_000_000))
MAX_BINARY_CHUNK = int(os.environ.get("CHATGPT_MAX_BINARY_CHUNK_BYTES", 8_000_000))
READONLY = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)
mcp = FastMCP(
    "TrueNAS Reader",
    host=os.environ.get("MCP_HOST", "0.0.0.0"),
    port=int(os.environ.get("MCP_PORT", "8000")),
    stateless_http=True,
    json_response=True,
)


def under_root(candidate: Path) -> Path:
    if candidate.is_symlink():
        raise ValueError("symbolic links are not readable")
    resolved = candidate.resolve(strict=True)
    try:
        resolved.relative_to(ROOT)
    except ValueError:
        raise ValueError("path escapes ChatGPT-Inbox")
    return resolved


def safe(relative: str) -> Path:
    p = PurePosixPath(relative.replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise ValueError("invalid relative path")
    return under_root(ROOT / Path(*p.parts))


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def info(path: Path) -> dict:
    p = under_root(path)
    if not p.is_file():
        raise ValueError("not a file")
    relative = p.relative_to(ROOT).as_posix()
    stat = p.stat()
    mime = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    return {
        "path": relative,
        "name": p.name,
        "bytes": stat.st_size,
        "mime": mime,
        "sha256": digest(p),
    }


def bounded_count(requested: int, maximum: int) -> int:
    return max(1, min(int(requested), maximum))


def read_range(path: Path, offset: int, count: int) -> tuple[bytes, int, bool]:
    if offset < 0:
        raise ValueError("offset must be >= 0")
    size = path.stat().st_size
    if offset > size:
        raise ValueError("offset exceeds file size")
    with path.open("rb") as stream:
        stream.seek(offset)
        data = stream.read(count)
    next_offset = offset + len(data)
    return data, next_offset, next_offset >= size


def require_zip(path: Path) -> Path:
    if not path.is_file():
        raise ValueError("not a file")
    if not zipfile.is_zipfile(path):
        raise ValueError("not a ZIP archive")
    return path


def zip_member(zf: zipfile.ZipFile, member_name: str) -> zipfile.ZipInfo:
    if not member_name or "\x00" in member_name:
        raise ValueError("invalid ZIP member name")
    try:
        return zf.getinfo(member_name)
    except KeyError:
        raise ValueError("ZIP member not found")


def read_zip_member_range(
    path: Path,
    member_name: str,
    offset: int,
    count: int,
) -> tuple[zipfile.ZipInfo, bytes, int, bool]:
    if offset < 0:
        raise ValueError("offset must be >= 0")
    with zipfile.ZipFile(path, "r") as zf:
        entry = zip_member(zf, member_name)
        if entry.is_dir():
            raise ValueError("ZIP member is a directory")
        if offset > entry.file_size:
            raise ValueError("offset exceeds ZIP member size")
        with zf.open(entry, "r") as stream:
            if offset:
                try:
                    stream.seek(offset)
                except (AttributeError, OSError):
                    remaining = offset
                    while remaining:
                        block = stream.read(min(1024 * 1024, remaining))
                        if not block:
                            break
                        remaining -= len(block)
                    if remaining:
                        raise ValueError("could not seek to requested ZIP member offset")
            data = stream.read(count)
        next_offset = offset + len(data)
        return entry, data, next_offset, next_offset >= entry.file_size


def zip_entry_dict(entry: zipfile.ZipInfo) -> dict:
    return {
        "name": entry.filename,
        "is_dir": entry.is_dir(),
        "bytes": entry.file_size,
        "compressed_bytes": entry.compress_size,
        "crc32": f"{entry.CRC:08x}",
        "compression": entry.compress_type,
    }


@mcp.tool(annotations=READONLY)
def list_files(relative_dir: str = "", limit: int = 200) -> list[dict]:
    """List one ChatGPT-Inbox directory. Read-only, symlink-rejecting and root-confined."""
    directory = ROOT if not relative_dir else safe(relative_dir)
    if not directory.is_dir():
        raise ValueError("not a directory")
    output = []
    for child in sorted(directory.iterdir(), key=lambda x: x.name.lower()):
        if child.is_symlink():
            continue
        checked = under_root(child)
        if checked.is_file():
            output.append(info(checked))
        elif checked.is_dir():
            output.append(
                {
                    "path": checked.relative_to(ROOT).as_posix(),
                    "name": checked.name,
                    "type": "directory",
                }
            )
        if len(output) >= max(1, min(limit, 1000)):
            break
    return output


@mcp.tool(annotations=READONLY)
def find_files(name_contains: str, limit: int = 100) -> list[dict]:
    """Find files by partial filename anywhere under ChatGPT-Inbox."""
    query = name_contains.casefold().strip()
    if not query:
        raise ValueError("empty search")
    output = []
    for candidate in ROOT.rglob("*"):
        if candidate.is_symlink():
            continue
        if candidate.is_file() and query in candidate.name.casefold():
            output.append(info(candidate))
            if len(output) >= max(1, min(limit, 500)):
                break
    return output


@mcp.tool(annotations=READONLY)
def list_batch(batch_id: str, limit: int = 500) -> list[dict]:
    """List every file belonging to one ChatGPT Drop batch id."""
    query = batch_id.strip()
    if not query or "/" in query or "\\" in query or ".." in query:
        raise ValueError("invalid batch id")
    output = []
    for candidate in ROOT.rglob("*"):
        if candidate.is_symlink():
            continue
        if candidate.is_file() and query in candidate.parts:
            output.append(info(candidate))
            if len(output) >= max(1, min(limit, 2000)):
                break
    return sorted(output, key=lambda x: x["path"])


@mcp.tool(annotations=READONLY)
def file_info(relative_path: str) -> dict:
    """Return exact metadata and SHA-256 for one file."""
    return info(safe(relative_path))


@mcp.tool(annotations=READONLY)
def read_text(relative_path: str, max_bytes: int = 2_000_000) -> str:
    """Read the first bounded UTF-8-ish text/log bytes without loading the whole file."""
    path = safe(relative_path)
    if not path.is_file():
        raise ValueError("not a file")
    count = bounded_count(max_bytes, MAX_TEXT_CHUNK)
    data, _, _ = read_range(path, 0, count)
    return data.decode("utf-8", errors="replace")


@mcp.tool(annotations=READONLY)
def read_text_chunk(
    relative_path: str,
    offset: int = 0,
    max_bytes: int = 2_000_000,
) -> dict:
    """Read one bounded byte-range from a text/log file. Use next_offset repeatedly for files of any size."""
    path = safe(relative_path)
    if not path.is_file():
        raise ValueError("not a file")
    count = bounded_count(max_bytes, MAX_TEXT_CHUNK)
    data, next_offset, eof = read_range(path, int(offset), count)
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "file_bytes": path.stat().st_size,
        "offset": int(offset),
        "bytes_read": len(data),
        "next_offset": next_offset,
        "eof": eof,
        "text": data.decode("utf-8", errors="replace"),
    }


@mcp.tool(annotations=READONLY)
def read_text_tail(relative_path: str, max_bytes: int = 2_000_000) -> dict:
    """Read the final bounded bytes of a text/log file without loading the whole file."""
    path = safe(relative_path)
    if not path.is_file():
        raise ValueError("not a file")
    size = path.stat().st_size
    count = min(size, bounded_count(max_bytes, MAX_TEXT_CHUNK))
    offset = max(0, size - count)
    data, next_offset, eof = read_range(path, offset, count)
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "file_bytes": size,
        "offset": offset,
        "bytes_read": len(data),
        "next_offset": next_offset,
        "eof": eof,
        "text": data.decode("utf-8", errors="replace"),
    }


@mcp.tool(annotations=READONLY)
def read_binary_chunk(
    relative_path: str,
    offset: int = 0,
    max_bytes: int = 2_000_000,
) -> dict:
    """Read one bounded binary byte-range as base64. Use next_offset repeatedly for files of any size."""
    path = safe(relative_path)
    if not path.is_file():
        raise ValueError("not a file")
    count = bounded_count(max_bytes, MAX_BINARY_CHUNK)
    data, next_offset, eof = read_range(path, int(offset), count)
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "file_bytes": path.stat().st_size,
        "offset": int(offset),
        "bytes_read": len(data),
        "next_offset": next_offset,
        "eof": eof,
        "base64": base64.b64encode(data).decode("ascii"),
    }


@mcp.tool(annotations=READONLY)
def zip_list(
    relative_path: str,
    offset: int = 0,
    limit: int = 200,
) -> dict:
    """List ZIP members with pagination without loading or extracting the archive. Archive size is not capped."""
    path = require_zip(safe(relative_path))
    start = max(0, int(offset))
    count = max(1, min(int(limit), 2000))
    with zipfile.ZipFile(path, "r") as zf:
        entries = zf.infolist()
        if start > len(entries):
            raise ValueError("offset exceeds ZIP entry count")
        page = entries[start : start + count]
        next_offset = start + len(page)
        return {
            "path": path.relative_to(ROOT).as_posix(),
            "archive_bytes": path.stat().st_size,
            "entries_total": len(entries),
            "offset": start,
            "returned": len(page),
            "next_offset": next_offset,
            "eof": next_offset >= len(entries),
            "entries": [zip_entry_dict(entry) for entry in page],
        }


@mcp.tool(annotations=READONLY)
def zip_find(
    relative_path: str,
    name_contains: str,
    offset: int = 0,
    limit: int = 200,
) -> dict:
    """Find ZIP members by partial name with pagination. Archive size is not capped."""
    path = require_zip(safe(relative_path))
    query = name_contains.casefold().strip()
    if not query:
        raise ValueError("empty search")
    start = max(0, int(offset))
    count = max(1, min(int(limit), 2000))
    with zipfile.ZipFile(path, "r") as zf:
        matches = [entry for entry in zf.infolist() if query in entry.filename.casefold()]
        if start > len(matches):
            raise ValueError("offset exceeds ZIP match count")
        page = matches[start : start + count]
        next_offset = start + len(page)
        return {
            "path": path.relative_to(ROOT).as_posix(),
            "archive_bytes": path.stat().st_size,
            "matches_total": len(matches),
            "offset": start,
            "returned": len(page),
            "next_offset": next_offset,
            "eof": next_offset >= len(matches),
            "entries": [zip_entry_dict(entry) for entry in page],
        }


@mcp.tool(annotations=READONLY)
def zip_member_info(relative_path: str, member_name: str) -> dict:
    """Return metadata for one exact ZIP member without extracting it."""
    path = require_zip(safe(relative_path))
    with zipfile.ZipFile(path, "r") as zf:
        entry = zip_member(zf, member_name)
        result = zip_entry_dict(entry)
        result["path"] = path.relative_to(ROOT).as_posix()
        return result


@mcp.tool(annotations=READONLY)
def zip_read_text_chunk(
    relative_path: str,
    member_name: str,
    offset: int = 0,
    max_bytes: int = 2_000_000,
) -> dict:
    """Read a bounded UTF-8-ish range from one ZIP member. Use next_offset repeatedly; archive/member size is not capped."""
    path = require_zip(safe(relative_path))
    count = bounded_count(max_bytes, MAX_TEXT_CHUNK)
    entry, data, next_offset, eof = read_zip_member_range(
        path,
        member_name,
        int(offset),
        count,
    )
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "member": entry.filename,
        "member_bytes": entry.file_size,
        "compressed_bytes": entry.compress_size,
        "offset": int(offset),
        "bytes_read": len(data),
        "next_offset": next_offset,
        "eof": eof,
        "text": data.decode("utf-8", errors="replace"),
    }


@mcp.tool(annotations=READONLY)
def zip_read_binary_chunk(
    relative_path: str,
    member_name: str,
    offset: int = 0,
    max_bytes: int = 2_000_000,
) -> dict:
    """Read a bounded binary range from one ZIP member as base64. Use next_offset repeatedly; archive/member size is not capped."""
    path = require_zip(safe(relative_path))
    count = bounded_count(max_bytes, MAX_BINARY_CHUNK)
    entry, data, next_offset, eof = read_zip_member_range(
        path,
        member_name,
        int(offset),
        count,
    )
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "member": entry.filename,
        "member_bytes": entry.file_size,
        "compressed_bytes": entry.compress_size,
        "offset": int(offset),
        "bytes_read": len(data),
        "next_offset": next_offset,
        "eof": eof,
        "base64": base64.b64encode(data).decode("ascii"),
    }


@mcp.tool(annotations=READONLY)
def fetch_image(relative_path: str) -> Image:
    """Fetch a supported image as one MCP image result. Large images should use read_binary_chunk."""
    path = safe(relative_path)
    if not path.is_file():
        raise ValueError("not a file")
    fmt = path.suffix.lower().lstrip(".")
    if fmt == "jpg":
        fmt = "jpeg"
    if fmt not in {"jpeg", "png", "gif", "webp", "bmp", "tiff"}:
        raise ValueError("image format not directly supported; use fetch_file/read_binary_chunk")
    if path.stat().st_size > MAX_BLOB:
        raise ValueError(
            "image exceeds single-response MCP blob guard; use read_binary_chunk "
            "or a type-specific reader"
        )
    return Image(data=path.read_bytes(), format=fmt)


@mcp.tool(annotations=READONLY)
def fetch_file(relative_path: str) -> EmbeddedResource:
    """Fetch one small arbitrary file as a single MCP embedded resource. Large files must use chunk/type-specific tools."""
    path = safe(relative_path)
    if not path.is_file():
        raise ValueError("not a file")
    if path.stat().st_size > MAX_BLOB:
        if zipfile.is_zipfile(path):
            raise ValueError(
                "file exceeds single-response MCP blob guard; ZIP archives have no archive-size ceiling "
                "when using zip_list/zip_find/zip_read_text_chunk/zip_read_binary_chunk"
            )
        raise ValueError(
            "file exceeds single-response MCP blob guard; file size itself is not capped: "
            "use read_text_chunk/read_binary_chunk or a type-specific reader"
        )
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    relative = path.relative_to(ROOT).as_posix()
    return EmbeddedResource(
        type="resource",
        resource=BlobResourceContents(
            uri=f"truenas://ChatGPT-Inbox/{relative}",
            mimeType=mime,
            blob=base64.b64encode(path.read_bytes()).decode("ascii"),
        ),
    )


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
