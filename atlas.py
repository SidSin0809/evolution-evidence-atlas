"""Build, validate and trace the portable Evolution Evidence Atlas. Python 3.11+."""

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
FORMAT = "1.0"
TAG = "v0.3.1"
ID = re.compile(r"^[a-z][a-z0-9_-]*:[a-zA-Z0-9_.-]+$")
NODE_TYPES = {"atlas", "release", "case", "claim", "decision", "evidence", "source", "dataset"}
RELATIONS = {
    "has_case": ("atlas", "case", "navigation"),
    "examines": ("case", "claim", "navigation"),
    "indexes_release": ("atlas", "release", "navigation"),
    "continues": ("release", "release", "lineage"),
    "locates_in": ("evidence", "source", "provenance"),
    "documented_in": ("evidence", "release", "provenance"),
    "supported_by": ("claim", "evidence", "scientific"),
    "qualified_by": ("claim", "evidence", "scientific"),
    "deposits": ("source", "dataset", "lineage"),
    "reuses_dataset": ("source", "dataset", "lineage"),
    "compares_sampling_units": ("evidence", "evidence", "comparison"),
    "has_decision": ("claim", "decision", "decision"),
    "supersedes_for_comparison": ("decision", "decision", "decision"),
    "based_on": ("decision", "evidence", "scientific"),
    "documented_by": ("decision", "evidence", "provenance"),
}
SOURCE_FILES = set("""
    .github/workflows/validate.yml .gitignore .zenodo.json README.md CONTRIBUTING.md CITATION.cff DATA_LICENSE.md
    DESCRIPTION.md RELEASE_NOTES.md
    THIRD_PARTY_NOTICES.md CHANGELOG.md atlas.py templates/index.html
    docs/.nojekyll docs/assets/atlas.css docs/assets/atlas.js docs/methods.md docs/data-dictionary.md docs/full-graph.md
    docs/workbench.html docs/assets/workbench.css docs/assets/workbench.js docs/research-workflows.md
    docs/history.md history.py
    evaluation/questions.json schemas/evidence.schema.json
    data/nodes.jsonl data/edges.jsonl data/sources.jsonl data/links.jsonl data/evidence.jsonl data/cases.json
    data/releases.json data/scope.json data/full_graph.json data/history.json data/history-verification.json
    full_graph.py graph_browser.py
""".split())
ALLOWED_OPTIONAL = {"LICENSE"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def emit(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def jsonl(rows):
    return "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows)


def read_json(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def read_lines(name):
    with (DATA / name).open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def index(records, label):
    result = {}
    for r in records:
        key = r["id"]
        require(key not in result, f"Duplicate {label} {key}")
        result[key] = r
    return result


def publication_url(raw):
    bits = urlsplit(raw)
    return bits.scheme == "https" and bool(bits.hostname) and not (
        bits.username or bits.password or bits.query or bits.fragment
    )


def release_graph(card):
    releases = index(card["releases"], "release")
    require(card["current"] in releases and releases[card["current"]]["sealed"], "Sealed current release required")
    nodes = []
    edges = []
    for key, release in releases.items():
        require(re.fullmatch(r"[a-z0-9_-]+", key), f"Malformed release ID {key}")
        require(release["family"] in {"corpus", "scoped", "pilot", "snapshot"}, f"Invalid release family {key}")
        require(release["sealed"] == (release["family"] != "snapshot"), f"Inconsistent release seal {key}")
        if release["date"]:
            datetime.fromisoformat(release["date"].replace("Z", "+00:00"))
        require(all(type(n) is int and n >= 0 for n in release["counts"].values()), f"Invalid count for {key}")
        require(set(release) == {"id", "label", "family", "date", "sealed", "parent", "parent_basis", "counts"},
                f"Unexpected release fields in {key}")
        lineage = set()
        current = key
        while current:
            require(current in releases and current not in lineage, f"Unknown parent or cycle at {key}")
            lineage.add(current)
            current = releases[current]["parent"]
        node = f"release:{key}"
        nodes.append({"id": node, "type": "release", "label": release["label"]})
        edges.append({"id": f"edge:index-release-{key}", "from": "atlas:evolution", "to": node,
                      "relation": "indexes_release", "kind": "navigation"})
        if release["parent"]:
            require(release["parent_basis"], f"Missing parent evidence for {key}")
            edges.append({"id": f"edge:parent-{key}", "from": node, "to": f"release:{release['parent']}",
                          "relation": "continues", "kind": "lineage", "explanation": release["parent_basis"]})
    return nodes, edges


def load_atlas():
    members = {name: read_lines(name + ".jsonl") for name in ("nodes", "edges", "sources", "evidence", "links")}
    members["cases"] = read_json("cases.json")
    members["release_catalog"] = read_json("releases.json")
    members["scope"] = read_json("scope.json")
    members["full_graph"] = read_json("full_graph.json")
    members["history"] = read_json("history.json")
    nodes, edges = release_graph(members["release_catalog"])
    members["nodes"].extend(nodes)
    members["edges"].extend(edges)
    return members


def validate_graph(atlas):
    full = atlas["full_graph"]
    release_info = index(atlas["release_catalog"]["releases"], "release")
    full_release = release_info[full["checkpoint"]]
    for key in ("nodes", "edges"):
        require(full["counts"][key] == full_release["counts"]["graph_"+key], f"Full graph {key} count differs")
    require(full["tag"] == TAG and full["checkpoint"] == atlas["scope"]["upstream_release"],
            "Full graph release identity differs")
    expected_archives = {"atlas-full-core.zip", "atlas-full-evidence.zip"}
    require({asset["name"] for asset in full["assets"]} == expected_archives and len(full["assets"]) == 2,
            "Full graph release asset inventory differs")
    for asset in full["assets"]:
        require(0 < asset["bytes"] < 2*1024**3 and re.fullmatch(r"[0-9a-f]{64}", asset["sha256"]),
                "Invalid full graph release asset binding")
    history = atlas["history"]
    snapshots = index(history["snapshots"], "historical snapshot")
    require(history["tag"] == TAG and history["current"] == full["checkpoint"]
            and history["current"] in snapshots, "Historical archive release identity differs")
    require(all(key in release_info or row["family"] == "layer" for key, row in snapshots.items()),
            "Snapshot outside the version catalog")
    require(history["restorable_bytes"] == sum(row["bytes"] for row in snapshots.values()),
            "Historical snapshot byte inventory differs")
    verification = read_json("history-verification.json")
    replays = index(verification.get("restored_and_queried", []), "historical restore receipt")
    require(verification.get("status") == "passed" and verification.get("manifest_sha256") == file_sha(DATA / "history.json")
            and verification.get("restored_and_queried_count") == verification.get("public_snapshot_checksum_matches") == len(snapshots)
            and verification.get("restored_database_bytes") == history["restorable_bytes"]
            and replays.keys() == snapshots.keys(), "Historical restore coverage differs from the uploaded manifest")
    for key, row in replays.items():
        snapshot = snapshots[key]
        require(row["sha256"] == row["restored_file_sha256"] == snapshot["sha256"]
                and row["original_sha256"] == snapshot["original_sha256"]
                and row["query_status"] == "passed"
                and all(row[field] == snapshot[field] for field in ("bytes", "nodes", "edges")),
                f"Historical restore receipt differs for {key}")
    parts = index([{"id": asset["name"], **asset} for asset in [*history["parts"], *history["assets"]]], "history asset")
    require(all(0 < asset["bytes"] < 2**31 and re.fullmatch(r"[0-9a-f]{64}", asset["sha256"]) for asset in parts.values()),
            "Invalid historical asset binding")
    nodes = index(atlas["nodes"], "node")
    edges = index(atlas["edges"], "edge")
    sources = index(atlas["sources"], "source")
    evidence = index(atlas["evidence"], "evidence")
    cases = index(atlas["cases"], "case")
    links = index(atlas["links"], "link")
    require(all(ID.fullmatch(key) for key in [*nodes, *edges, *links]), "Invalid graph identifier")
    types = {key: rec["type"] for key, rec in nodes.items()}
    require(set(types.values()) <= NODE_TYPES, "Unknown node type")
    graph = set()
    for edge in edges.values():
        left, right, relation = edge["from"], edge["to"], edge["relation"]
        require((types.get(left), types.get(right), edge["kind"]) == RELATIONS.get(relation), f"Invalid edge {edge['id']}")
        triple = (left, relation, right)
        require(triple not in graph, f"Duplicate relation {triple}")
        graph.add(triple)
    for source in sources.values():
        require(types.get(source["id"]) == ("dataset" if source["kind"] == "dataset" else "source"),
                f"Source node missing {source['id']}")
        require(source["identifier_type"] in ("DOI", "ISBN") and source["identifier"], f"No citation ID for {source['id']}")
        require(any(link["source_id"] == source["id"] for link in links.values()), f"No publication link for {source['id']}")
    for link in links.values():
        require(link["source_id"] in sources and publication_url(link["url"]), f"Invalid publication link {link['id']}")
    evidence_schema = json.loads((ROOT / "schemas/evidence.schema.json").read_text(encoding="utf-8"))
    for row in evidence.values():
        key = row["id"]
        require(set(row) == set(evidence_schema["required"]), f"Unexpected evidence fields in {key}")
        require(row["role"] in evidence_schema["properties"]["role"]["enum"], f"Invalid evidence role in {key}")
        require(types.get(key) == "evidence" and row["source_id"] in sources, f"Evidence source missing {key}")
        require((key, "locates_in", row["source_id"]) in graph, f"Missing exact citation edge {key}")
        require((key, "documented_in", "release:" + row["release_id"]) in graph, f"Missing release edge {key}")
        require(row["limits"] and row["locator"]["reference"], f"Evidence needs a locator and scope {key}")
        for field in ("physical_pages", "printed_pages"):
            coords = row["locator"][field]
            require(all(type(n) is int and n > 0 for n in coords) and len(coords) == len(set(coords)), f"Invalid page coordinate {key}")
        group = row["independence_group"]
        if group:
            require(types.get(group) == "dataset", f"Unknown data lineage {group}")
            require(any((row["source_id"], relation, group) in graph for relation in ("reuses_dataset", "deposits")),
                    f"Missing lineage evidence for {key}")
    seen_evidence = set()
    for case in cases.values():
        key = case["id"]
        require(types.get(key) == "case", f"No node for case {key}")
        paths = [n for layer in case["layers"] for n in layer]
        require(len(paths) == len(set(paths)) and all(n in nodes for n in paths), f"Invalid case graph {key}")
        require(case["claim"] in paths and types[case["claim"]] == "claim", f"No leading claim for {key}")
        visible = {n for n in paths if types[n] == "evidence"}
        require(bool(visible), f"No scientific evidence for {key}")
        require(all(evidence[n]["source_id"] in paths for n in visible), f"No visible origin for {key}")
        seen_evidence.update(visible)
    require(seen_evidence == set(evidence), "An evidence record is absent from the case views")
    questions = json.loads((ROOT / "evaluation/questions.json").read_text(encoding="utf-8"))["items"]
    for question in questions:
        visible = set(sum(cases[question["case"]]["layers"], []))
        require(set(question["required"]) <= visible, f"An evaluation witness is missing for {question['id']}")
    return {"nodes": len(nodes), "edges": len(edges), "cases": len(cases), "evidence": len(evidence),
            "source_records": len(sources), "source_links": len(links),
            "versions": len(atlas["release_catalog"]["releases"]), "restorable_snapshots": len(snapshots),
            "verified_snapshot_restores": len(replays)}


def web_assets(atlas):
    template = (ROOT / "templates/index.html").read_text(encoding="utf-8")
    data = json.dumps(atlas, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    generated = {"docs/index.html": template.replace("ATLAS_PAYLOAD", data)}
    for name in ("nodes", "edges", "sources", "links", "evidence"):
        generated[f"docs/data/{name}.jsonl"] = jsonl(atlas[name])
    generated["docs/data/releases.json"] = emit(atlas["release_catalog"])
    generated["docs/data/full_graph.json"] = emit(atlas["full_graph"])
    generated["docs/data/history.json"] = emit(atlas["history"])
    generated["docs/data/history-verification.json"] = (DATA / "history-verification.json").read_text(encoding="utf-8")
    generated["docs/data/questions.json"] = (ROOT / "evaluation/questions.json").read_text(encoding="utf-8")
    return generated


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def candidate_manifest(summary, generated):
    paths = SOURCE_FILES | set(generated) | {name for name in ALLOWED_OPTIONAL if (ROOT / name).is_file()}
    entries = []
    for name in sorted(paths):
        path = ROOT / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(ROOT), f"Unexpected release file {name}")
        require(path.stat().st_size < 25 * 1024**2, f"Candidate file exceeds the browser upload limit {name}")
        text = path.read_text(encoding="utf-8")
        local_uri = "file:" + "/" * 3
        require(local_uri not in text.lower() and not re.search(
            r"(?i)(?:[A-Z]:[\\/](?:Users|Codex)[\\/]|-----BEGIN (?:RSA |OPENSSH )?PRIVATE KEY-----|ghp_[A-Za-z0-9]{30,})", text
        ),
                f"Local path or secret pattern in {name}")
        entries.append({"path": name, "bytes": path.stat().st_size, "sha256": file_sha(path)})
    return {"schema_version": FORMAT, "candidate": TAG, "coverage": summary, "files": entries}


def build_or_check(atlas, build):
    summary = validate_graph(atlas)
    generated = web_assets(atlas)
    for name, content in generated.items():
        path = ROOT / name
        if build:
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(content, encoding="utf-8", newline="\n")
        else:
            require(path.is_file() and path.read_bytes() == content.encode("utf-8"), f"Rebuild the stale file {name}")
    manifest = candidate_manifest(summary, generated)
    manifest_path = ROOT / "CANDIDATE_MANIFEST.json"
    if build:
        manifest_path.write_text(emit(manifest), encoding="utf-8", newline="\n")
    else:
        require(json.loads(manifest_path.read_text(encoding="utf-8")) == manifest, "Candidate file bindings changed")
    files = {p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
             if p.is_file() and not {".git", "__pycache__"} & set(p.relative_to(ROOT).parts)}
    expected = {r["path"] for r in manifest["files"]} | {"CANDIDATE_MANIFEST.json"}
    require(files == expected, f"Upload list drift: {sorted(files ^ expected)}")
    return {**summary, "files": len(expected), "bytes": sum((ROOT / name).stat().st_size for name in expected)}


def trace(atlas, key):
    nodes = index(atlas["nodes"], "node")
    require(key in nodes, f"Unknown node {key}")
    seen = {key}
    edges = []
    frontier = {key}
    while frontier:
        current = [e for e in atlas["edges"] if e["from"] in frontier and e["relation"] != "continues"]
        edges.extend(current)
        found = {e["to"] for e in current} - seen
        seen.update(found)
        frontier = found
    evidence = [row for row in atlas["evidence"] if row["id"] in seen]
    return {"origin": key, "nodes": [nodes[n] for n in sorted(seen)], "edges": edges,
            "evidence": evidence, "publications": [s for s in atlas["sources"] if s["id"] in seen],
            "links": [link for link in atlas["links"] if link["source_id"] in seen]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build")
    sub.add_parser("validate")
    route = sub.add_parser("trace")
    route.add_argument("id")
    args = parser.parse_args()
    try:
        atlas = load_atlas()
        if args.command == "trace":
            validate_graph(atlas)
            result = trace(atlas, args.id)
        else:
            result = build_or_check(atlas, args.command == "build")
    except (OSError, ValueError) as exc:
        parser.exit(1, str(exc) + "\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
