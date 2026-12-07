"""Verify, restore and query the full historical Evolution Evidence Atlas."""

import argparse
import hashlib
import json
import sqlite3
import struct
import sys
import zlib
from array import array
from contextlib import ExitStack, closing
from functools import lru_cache
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

MANIFEST = "atlas-history-manifest.json"
INDEX = "atlas-history-index.zip"
EVIDENCE = "atlas-history-evidence.zip"
FRAME = struct.Struct("<HQII")
ROOT = Path(__file__).resolve().parent


def sha_stream(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_manifest(folder):
    incoming = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    pinned = json.loads((ROOT / "data/history.json").read_text(encoding="utf-8"))
    check(incoming == pinned, "The historical asset manifest differs from this atlas release")
    return incoming


class History:
    def __init__(self, folder, manifest, stack):
        self.folder = folder.resolve()
        self.manifest = manifest
        self.snapshots = {row["id"]: row for row in manifest["snapshots"]}
        self.index = stack.enter_context(ZipFile(self.folder / INDEX))
        self.frames = list(FRAME.iter_unpack(self.index.read("frames.bin")))
        self.width = manifest["pages_per_frame"]
        self.size = manifest["page_size"]
        self.close_streams = stack.enter_context(ExitStack())
        self.streams = {}
        # Each cache belongs to one opened archive.
        self.frame = lru_cache(maxsize=96)(self.frame)
        stack.callback(self.frame.cache_clear)
        check(len(self.frames) == manifest["frame_count"], "Unexpected frame count")
        expected = {"frames.bin", *(f"maps/{key}.bin" for key in self.snapshots)}
        check(set(self.index.namelist()) == expected and len(self.index.namelist()) == len(expected),
              "Unexpected archive map inventory")
        self.validate_frame_index()

    def validate_frame_index(self):
        limits = [0] * len(self.manifest["parts"])
        for part, offset, length, pages in self.frames:
            check(1 <= part <= len(limits) and 0 < pages <= self.width and length > 0,
                  "Invalid data-frame index")
            check(limits[part - 1] == offset, "Frame offsets are not contiguous")
            limits[part - 1] += length
        check(limits == [row["bytes"] for row in self.manifest["parts"]], "Frame sizes differ from part sizes")

    def snapshot(self, release):
        check(release in self.snapshots, f"No SQLite snapshot for {release}")
        return self.snapshots[release]

    def mapping(self, release):
        record = self.snapshot(release)
        data = array("I")
        data.frombytes(self.index.read(f"maps/{release}.bin"))
        if sys.byteorder != "little":
            data.byteswap()
        check(data.itemsize == 4 and len(data) == record["pages"] ==
              (record["bytes"] + self.size - 1) // self.size, f"Invalid snapshot size for {release}")
        return data

    def checked_frames(self, release):
        frames = set()
        for number in self.mapping(release):
            frame, page = divmod(number, self.width)
            check(frame < len(self.frames) and page < self.frames[frame][3], f"Unbound page in {release}")
            frames.add(frame)
        return frames

    def required_files(self, release):
        parts = sorted({self.frames[frame][0] for frame in self.checked_frames(release)})
        return [MANIFEST, INDEX, *(self.manifest["parts"][part - 1]["name"] for part in parts)]

    def frame(self, frame):
        part, offset, length, pages = self.frames[frame]
        if part not in self.streams:
            name = self.manifest["parts"][part - 1]["name"]
            self.streams[part] = self.close_streams.enter_context((self.folder / name).open("rb"))
        stream = self.streams[part]
        stream.seek(offset)
        packed = stream.read(length)
        check(len(packed) == length, f"Missing frame data in part {part}")
        data = zlib.decompress(packed)
        check(len(data) == pages * self.size, "Frame decompressed to the wrong size")
        return data

    def replay(self, release, output=None):
        snapshot = self.snapshot(release)
        checksum = hashlib.sha256()
        remaining = snapshot["bytes"]
        buffer = bytearray()
        for number in self.mapping(release):
            frame, page = divmod(number, self.width)
            check(frame < len(self.frames) and page < self.frames[frame][3], f"Unbound page in {release}")
            raw = self.frame(frame)
            length = min(self.size, remaining)
            buffer.extend(raw[page * self.size:page * self.size + length])
            remaining -= length
            if len(buffer) >= 4 * 1024**2:
                checksum.update(buffer)
                if output is not None:
                    output.write(buffer)
                buffer.clear()
        checksum.update(buffer)
        if output is not None:
            output.write(buffer)
        check(not remaining and checksum.hexdigest() == snapshot["sha256"], f"Snapshot digest differs for {release}")
        return {"id": release, "bytes": snapshot["bytes"], "sha256": snapshot["sha256"]}


def archive_check(history):
    manifest = history.manifest
    assets = [*manifest["parts"], *manifest["assets"]]
    for asset in assets:
        path = history.folder / asset["name"]
        with path.open("rb") as stream:
            check(path.stat().st_size == asset["bytes"] and sha_stream(stream) == asset["sha256"],
                  f"Asset digest differs for {path.name}")
    for release in history.snapshots:
        history.checked_frames(release)
    return {"assets_verified": len(assets), "snapshot_maps_verified": len(history.snapshots),
            "archive_bytes": sum(asset["bytes"] for asset in assets)}


def write_new(target, write):
    target.parent.mkdir(parents=True, exist_ok=True)
    stream = target.open("xb")
    try:
        with stream:
            return write(stream)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def evidence_registry(folder):
    with ZipFile(folder / EVIDENCE) as archive:
        return json.loads(archive.read("registry.json"))


def extract_evidence(folder, row, target):
    name = "objects/" + row["sha256"]
    def copy(stream):
        checksum = hashlib.sha256()
        with ZipFile(folder / EVIDENCE) as archive:
            check(archive.getinfo(name).file_size == row["bytes"], "Evidence size differs")
            with archive.open(name) as data:
                while chunk := data.read(1024**2):
                    checksum.update(chunk)
                    stream.write(chunk)
        check(checksum.hexdigest() == row["sha256"], "Evidence digest differs")
    write_new(target, copy)
    return {"path": row["path"], "bytes": row["bytes"], "sha256": row["sha256"]}


def trace(database, node, limit):
    uri = database.resolve(strict=True).as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT * FROM nodes WHERE node_id=?", (node,)).fetchone()
        check(row is not None, "No matching node in this snapshot")
        def incident(field):
            sql = f"SELECT * FROM edges WHERE {field}=? ORDER BY edge_id LIMIT ?"
            return [dict(item) for item in db.execute(sql, (node, limit))]
        portable_id = "n" + hashlib.sha256(node.encode("utf-8")).hexdigest()[:32]
        return {"node": dict(row), "portable_node_id": portable_id, "outgoing": incident("from_node_id"),
                "incoming": incident("to_node_id"), "limit_each_direction": limit}


def commands():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("list", "files", "verify", "restore", "evidence", "extract-evidence"):
        cmd = sub.add_parser(name)
        cmd.add_argument("folder", type=Path, help="Folder with the downloaded release assets")
        if name in {"files", "restore", "evidence"}:
            cmd.add_argument("release")
        if name == "extract-evidence":
            cmd.add_argument("path")
        if name in {"restore", "extract-evidence"}:
            cmd.add_argument("target", type=Path)
        if name == "verify":
            cmd.add_argument("--replay", metavar="RELEASE", action="append", default=[])
    row = sub.add_parser("trace")
    row.add_argument("database", type=Path)
    row.add_argument("node")
    row.add_argument("--limit", type=int, choices=range(1, 101), default=20, metavar="1-100")
    return parser


def run(args):
    if args.command == "trace":
        return trace(args.database, args.node, args.limit)
    manifest = read_manifest(args.folder)
    if args.command == "list":
        return manifest["snapshots"]
    if args.command == "evidence":
        return [row for row in evidence_registry(args.folder)
                if any(binding["release"] == args.release for binding in row["bindings"])]
    if args.command == "extract-evidence":
        path = PurePosixPath(args.path).as_posix()
        row = next((row for row in evidence_registry(args.folder) if row["path"] == path), None)
        check(row is not None, "No matching evidence path in this archive")
        return extract_evidence(args.folder, row, args.target)
    with ExitStack() as stack:
        history = History(args.folder, manifest, stack)
        if args.command == "files":
            return history.required_files(args.release)
        if args.command == "verify":
            return {**archive_check(history), "replayed": [history.replay(r) for r in args.replay]}
        return write_new(args.target, lambda stream: history.replay(args.release, stream))


def main():
    parser = commands()
    try:
        print(json.dumps(run(parser.parse_args()), ensure_ascii=True, indent=2))
    except (OSError, ValueError, BadZipFile, sqlite3.Error, struct.error, zlib.error) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()
