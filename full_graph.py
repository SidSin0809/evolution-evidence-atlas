"""Verify, unpack and query the complete portable graph. Python 3.11+."""
import argparse
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

MANIFEST = "atlas-full-manifest.json"
MEMBERS = {
    "atlas-full-core.zip": "atlas-core.sqlite3",
    "atlas-full-evidence.zip": "atlas-evidence.sqlite3",
}
CORE = MEMBERS["atlas-full-core.zip"]
EVIDENCE = MEMBERS["atlas-full-evidence.zip"]


def sha(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def read_manifest(folder):
    current = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
    bundled = json.loads((Path(__file__).resolve().parent / "data/full_graph.json").read_text(encoding="utf-8"))
    if current != bundled:
        raise ValueError("The download manifest differs from this atlas version")
    if {x["name"]: x["member"] for x in current["assets"]} != MEMBERS or len(current["assets"]) != len(MEMBERS):
        raise ValueError("Unexpected release assets")
    return current


def verify(folder):
    current = read_manifest(folder)
    for asset in current["assets"]:
        path = folder / asset["name"]
        with path.open("rb") as stream:
            if path.stat().st_size != asset["bytes"] or sha(stream) != asset["sha256"]:
                raise ValueError(f"Download checksum differs: {path.name}")
        with ZipFile(path) as archive:
            expected = asset["member"]
            if archive.namelist() != [expected] or archive.getinfo(expected).file_size != asset["member_bytes"]:
                raise ValueError(f"Unexpected archive members: {path.name}")
            with archive.open(expected) as stream:
                if sha(stream) != asset["member_sha256"]:
                    raise ValueError(f"Database checksum differs: {expected}")
    return {"verified": len(MEMBERS), "release": current["tag"], "counts": current["counts"]}


def unpack(folder, target):
    result = verify(folder)
    target.mkdir(parents=True, exist_ok=True)
    plans = [(archive, member, target / member, target / (member + ".partial")) for archive, member in MEMBERS.items()]
    if any(path.exists() or path.is_symlink() for _, _, final, temp in plans for path in (final, temp)):
        raise ValueError("The destination already has an atlas database or partial download")
    for archive_name, member, final, temp in plans:
        with ZipFile(folder / archive_name) as archive, archive.open(member) as stream, temp.open("xb") as output:
            shutil.copyfileobj(stream, output, 1024**2)
        temp.rename(final)
    return {**result, "unpacked": list(MEMBERS.values())}


def connect(folder, member):
    p = (folder / member).resolve(strict=True)
    db = sqlite3.connect(p.as_uri()+"?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def records(db, sql, params=()):
    return [dict(row) for row in db.execute(sql, params)]


def lookup(folder, case):
    with closing(connect(folder,EVIDENCE)) as db:
        row = records(db,"SELECT * FROM case_evidence WHERE case_evidence_id = ?", (case,))
    if not row:
        raise ValueError(f"Unknown case evidence: {case}")
    return row[0]


def search(folder, kind, source, after, limit):
    with closing(connect(folder, CORE)) as db:
        return records(db, """
        SELECT n.id,n.number,t.name AS type,n.source_id,n.collection
        FROM nodes n JOIN node_types t ON t.number=n.type
        WHERE n.number>? AND (? IS NULL OR t.name=?) AND (? IS NULL OR n.source_id=?)
        ORDER BY n.number LIMIT ?
        """, (after,kind,kind,source,source,limit))


def trace(folder, id, limit, after):
    with closing(connect(folder, CORE)) as core, closing(connect(folder,EVIDENCE)) as ev:
        node = records(core, """SELECT n.id,n.number,t.name AS type,n.source_id,n.collection
            FROM nodes n JOIN node_types t ON t.number=n.type WHERE n.id=?""", (id,))
        if not node:
            raise ValueError(f"Unknown graph node: {id}")
        number = node[0]["number"]
        sql = """SELECT e.id,e.number,a.id AS source,b.id AS target,t.relation,t.kind
            FROM edges e JOIN edge_types t ON t.number=e.type
            JOIN nodes a ON a.number=e.source JOIN nodes b ON b.number=e.target"""
        outgoing = records(core,sql+" WHERE e.source=? AND e.number>? ORDER BY e.number LIMIT ?",(number,after,limit))
        incoming = records(core,sql+" WHERE e.target=? AND e.number>? ORDER BY e.number LIMIT ?",(number,after,limit))
        for row in outgoing+incoming:
            row["evidence_references"] = records(ev,"SELECT ordinal,evidence_id FROM edge_evidence WHERE edge_number=? ORDER BY ordinal",(row["number"],))
        return {
            "node": node[0],
            "source": records(core,"SELECT * FROM sources WHERE id=?",(node[0]["source_id"],)),
            "witness": records(ev,"SELECT * FROM node_witnesses WHERE node_id=?",(id,)),
            "outgoing": outgoing, "incoming": incoming,
            "baseline_evidence": records(ev,"SELECT * FROM baseline_evidence_links WHERE evidence_node_id=?",(id,)),
            "continuation_link": records(ev,"SELECT * FROM continuation_links WHERE link_id=?",(id,)),
            "assertion_route": records(ev,"SELECT * FROM assertion_routes WHERE node_id=?",(id,)),
            "assertion_path_steps": records(ev,"SELECT * FROM assertion_path_steps WHERE node_id=? ORDER BY category,step",(id,)),
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("verify").add_argument("folder", type=Path)
    unpack_cmd = commands.add_parser("unpack")
    unpack_cmd.add_argument("folder", type=Path)
    unpack_cmd.add_argument("target", type=Path)
    lookup_cmd = commands.add_parser("lookup")
    lookup_cmd.add_argument("folder", type=Path)
    lookup_cmd.add_argument("case_id")
    find_cmd = commands.add_parser("find")
    find_cmd.add_argument("folder", type=Path)
    find_cmd.add_argument("--type")
    find_cmd.add_argument("--source")
    trace_cmd = commands.add_parser("trace")
    trace_cmd.add_argument("folder", type=Path)
    trace_cmd.add_argument("node_id")
    serve_cmd = commands.add_parser("serve", help="Open the full graph explorer on this computer")
    serve_cmd.add_argument("folder", type=Path)
    serve_cmd.add_argument("--port", type=int, default=8765)
    for cmd in (find_cmd,trace_cmd):
        cmd.add_argument("--limit", type=int, choices=range(1,501), metavar="1-500", default=25)
        cmd.add_argument("--after", type=int, default=0)
    args = parser.parse_args()
    try:
        if args.command == "serve":
            from graph_browser import serve

            serve(args.folder, args.port)
            return
        if args.command == "verify":
            output = verify(args.folder)
        elif args.command == "unpack":
            output = unpack(args.folder,args.target)
        elif args.command == "lookup":
            output = lookup(args.folder,args.case_id)
        elif args.command == "find":
            output = search(args.folder,args.type,args.source,args.after,args.limit)
        else:
            output = trace(args.folder,args.node_id,args.limit,args.after)
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, str(exc)+"\n")
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
