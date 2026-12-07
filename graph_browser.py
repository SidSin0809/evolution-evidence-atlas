"""Read-only browser for the portable SQLite release."""
import json
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from full_graph import CORE, EVIDENCE, connect, lookup, records, sha

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
PAGE = 25
MEDIA = {".html": "text/html", ".js": "text/javascript", ".css": "text/css",
         ".md": "text/plain", ".json": "application/json", ".jsonl": "text/plain"}
REGISTERS = {
    "continuation_links": ("Continuation links", "link_id", "source_id", "target_source_id"),
    "baseline_evidence_links": ("Baseline evidence links", "link_id", "evidence_node_id", "source_id"),
    "section_evidence_states": ("Section evidence states", "section", "record"),
    "evidence_gap_dispositions": ("Evidence gap dispositions", "source_id", "claim_id", "current_decision_node"),
    "adjudication_scope_links": ("Adjudication scope links", "decision_node", "scope_node"),
    "restored_record_provenance": ("Restored record provenance", "from_node", "to_node"),
}


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def text_param(options, key, maximum=160):
    value = options.get(key, [""])[0]
    if len(value) > maximum:
        raise ValueError(f"{key} is too long")
    return value


def cursor(options):
    value = text_param(options, "after", 12) or "0"
    if not value.isascii() or not value.isdecimal():
        raise ValueError("Invalid page cursor")
    return int(value)


def page(items, key):
    return {"rows": items[:PAGE], "next": items[PAGE - 1][key] if len(items) > PAGE else None}


class GraphBrowser:
    def __init__(self, folder):
        self.folder = folder
        self.manifest = load("full_graph.json")
        for asset in self.manifest["assets"]:
            path = folder / asset["member"]
            with path.open("rb") as stream:
                if path.stat().st_size != asset["member_bytes"] or sha(stream) != asset["member_sha256"]:
                    raise ValueError(f"Database does not match the release manifest: {path.name}")
        catalog = load("releases.json")
        self.releases = {row["id"]: row for row in catalog["releases"]}
        self.current = catalog["current"]
        self.historical = {row["id"]: row for row in load("history.json")["snapshots"]}
        with closing(connect(folder, CORE)) as db:
            self.node_types = [row[0] for row in db.execute("SELECT name FROM node_types ORDER BY name")]
            self.collections = [row[0] for row in db.execute("SELECT DISTINCT collection FROM nodes WHERE collection<>'' ORDER BY collection")]
            self.edge_kinds = [row[0] for row in db.execute("SELECT DISTINCT kind FROM edge_types ORDER BY kind")]
        with (ROOT / "data/evidence.jsonl").open(encoding="utf-8") as stream:
            self.cases = {row["id"]: row for row in map(json.loads, stream)}

    def meta(self, options):
        return {"tag": self.manifest["tag"], "checkpoint": self.manifest["checkpoint"],
                "counts": self.manifest["counts"], "node_types": self.node_types,
                "collections": self.collections, "edge_kinds": self.edge_kinds,
                "cases": [{key: row[key] for key in ("id", "label")} for row in self.cases.values()],
                "current": self.current, "releases": list(self.releases.values()),
                "registers": {key: spec[0] for key, spec in REGISTERS.items()}}

    def browse(self, options):
        kind = text_param(options, "type") or None
        collection = text_param(options, "collection") or None
        source = text_param(options, "source") or None
        with closing(connect(self.folder, CORE)) as db:
            result = records(db, """
                SELECT n.id, n.number, t.name AS type, n.source_id, n.collection
                FROM nodes n JOIN node_types t ON t.number=n.type
                WHERE n.number>? AND (? IS NULL OR t.name=?) AND (? IS NULL OR n.collection=?)
                    AND (? IS NULL OR n.source_id=?)
                ORDER BY n.number LIMIT ?
            """, (cursor(options), kind, kind, collection, collection, source, source, PAGE+1))
        return page(result, "number")

    def resolve(self, options):
        ref = text_param(options, "ref")
        if not ref:
            raise ValueError("Enter a node ID, source ID, case ID or DOI")
        if ref.startswith("evidence:"):
            binding = lookup(self.folder, ref)
            return {"id": binding["upstream_node_id"], "case_context": self.cases[ref]}
        ref = ref.removeprefix("https://doi.org/")
        with closing(connect(self.folder, CORE)) as db:
            node = db.execute("SELECT id FROM nodes WHERE id=?", (ref,)).fetchone()
            if node:
                return {"id": node["id"]}
            sources = records(db, """
                SELECT DISTINCT n.id, s.collection, s.doi FROM sources s JOIN nodes n ON n.number=s.node
                WHERE s.id=? OR s.doi=? COLLATE NOCASE ORDER BY s.collection, n.id
            """, (ref, ref))
        if not sources:
            raise ValueError("No matching node or source")
        return {"id": sources[0]["id"]} if len(sources) == 1 else {"matches": sources}

    def node(self, options):
        key = text_param(options, "id")
        with closing(connect(self.folder, CORE)) as db, closing(connect(self.folder, EVIDENCE)) as ev:
            node = db.execute("""
                SELECT n.id,n.number,t.name AS type,n.source_id,n.collection
                FROM nodes n JOIN node_types t ON t.number=n.type WHERE n.id=?
            """, (key,)).fetchone()
            if not node:
                raise ValueError("Unknown graph node")
            by_node = (key,)
            result = {
                "node": dict(node),
                "source": records(db, "SELECT * FROM sources WHERE id=?", (node["source_id"],)),
                "witness": records(ev, "SELECT * FROM node_witnesses WHERE node_id=?", by_node),
                "assertion_route": records(ev, "SELECT * FROM assertion_routes WHERE node_id=?", by_node),
                "path_steps": records(ev, "SELECT * FROM assertion_path_steps WHERE node_id=? ORDER BY category,step", by_node),
                "baseline_evidence": records(ev, "SELECT * FROM baseline_evidence_links WHERE evidence_node_id=?", by_node),
                "continuation_link": records(ev, "SELECT * FROM continuation_links WHERE link_id=?", by_node),
                "artifact_records": records(ev, """
                    SELECT generation,role,state,bytes,sections FROM workspace_artifact_index
                    WHERE node_id=? ORDER BY generation DESC
                """, by_node),
            }
        return result

    def edges(self, options):
        key = text_param(options, "id")
        direction = text_param(options, "direction") or "out"
        if direction not in ("out", "in"):
            raise ValueError("Unknown edge direction")
        start, end = ("source", "target") if direction == "out" else ("target", "source")
        kind = text_param(options, "kind") or None
        with closing(connect(self.folder, CORE)) as db, closing(connect(self.folder, EVIDENCE)) as ev:
            node = db.execute("SELECT number FROM nodes WHERE id=?", (key,)).fetchone()
            if not node:
                raise ValueError("Unknown graph node")
            result = records(db, f"""
                SELECT e.id,e.number,n.id AS neighbor,t.relation,t.kind,nt.name AS neighbor_type
                FROM edges e JOIN edge_types t ON t.number=e.type
                JOIN nodes n ON n.number=e.{end} JOIN node_types nt ON nt.number=n.type
                WHERE e.{start}=? AND e.number>? AND (? IS NULL OR t.kind=?)
                ORDER BY e.number LIMIT ?
            """, (node["number"], cursor(options), kind, kind, PAGE+1))
            output = page(result, "number")
            for row in output["rows"]:
                row["evidence"] = records(ev, """
                    SELECT ordinal,evidence_link_id,evidence_id FROM edge_evidence
                    WHERE edge_number=? ORDER BY ordinal
                """, (row["number"],))
        return output

    def coverage(self, options):
        state = text_param(options, "state") or None
        with closing(connect(self.folder, EVIDENCE)) as db:
            states = records(db, "SELECT state,count(*) AS records FROM assertion_routes GROUP BY state ORDER BY records DESC")
            rows = records(db, """
                SELECT rowid AS number,node_id,source_id,role,state,direct_endpoints,reachable_endpoints,assessed_coordinate_endpoints
                FROM assertion_routes WHERE rowid>? AND (? IS NULL OR state=?) ORDER BY rowid LIMIT ?
            """, (cursor(options), state, state, PAGE+1))
        return {"states": states, **page(rows, "number")}

    def registry(self, options):
        key = text_param(options, "table")
        if key not in REGISTERS:
            raise ValueError("Unknown evidence register")
        ref = text_param(options, "ref")
        # SQL identifiers come from the fixed register specification. Only data values are bound.
        _, *identifiers = REGISTERS[key]
        predicate = " AND (" + " OR ".join(f"{field}=?" for field in identifiers) + ")" if ref else ""
        with closing(connect(self.folder, EVIDENCE)) as db:
            rows = records(db, f"SELECT rowid AS number,* FROM {key} WHERE rowid>?{predicate} ORDER BY rowid LIMIT ?",
                           (cursor(options), *([ref] * len(identifiers) if ref else []), PAGE+1))
        return {"total": self.manifest["counts"][key], "match_fields": identifiers, **page(rows, "number")}

    def release(self, options):
        key = text_param(options, "id") or self.current
        release = self.releases.get(key)
        if not release:
            raise ValueError("Unknown release")
        parent = self.releases.get(release["parent"])
        lineage = []
        ancestor = parent
        while ancestor:
            lineage.append({"id": ancestor["id"], "label": ancestor["label"]})
            ancestor = self.releases.get(ancestor["parent"])
        with closing(connect(self.folder, EVIDENCE)) as db:
            binding = db.execute("SELECT id FROM atlas_release_nodes WHERE release_id=?", (key,)).fetchone()
            counts = records(db, "SELECT availability,count(*) AS records FROM atlas_artifact_links WHERE release_id=? GROUP BY availability", (key,))
            rows = records(db, """
                SELECT rowid AS number,workspace_record_id,digest,recorded_bytes,observed_bytes,availability
                FROM atlas_artifact_links WHERE release_id=? AND rowid>? ORDER BY rowid LIMIT ?
            """, (key, cursor(options), PAGE+1))
        deltas = {}
        if parent and parent["family"] == release["family"]:
            for label, value in release["counts"].items():
                if label in parent["counts"] and label in {"graph_nodes", "graph_edges", "source_files", "collections"}:
                    deltas[label] = value-parent["counts"][label]
        return {"release": release, "parent": parent, "lineage": lineage, "same_family_count_deltas": deltas,
                "overlay_id": binding["id"] if binding else None, "availability": counts,
                "historical_database": self.historical.get(key), **page(rows, "number")}

    def provenance(self, options):
        key = text_param(options, "id")
        with closing(connect(self.folder, EVIDENCE)) as db:
            node = db.execute("SELECT * FROM atlas_release_nodes WHERE id=?", (key,)).fetchone()
            if not node:
                raise ValueError("Unknown release graph node")
            rows = records(db, """
                SELECT e.rowid AS number,e.source,e.target,e.relation,x.type AS source_type,y.type AS target_type
                FROM atlas_release_edges e JOIN atlas_release_nodes x ON x.id=e.source JOIN atlas_release_nodes y ON y.id=e.target
                WHERE e.rowid>? AND (e.source=? OR e.target=?) ORDER BY e.rowid LIMIT ?
            """, (cursor(options), key, key, PAGE+1))
        return {"node": dict(node), **page(rows, "number")}

    def compare(self, options):
        a, b = (text_param(options, key) for key in ("left", "right"))
        with closing(connect(self.folder, EVIDENCE)) as db:
            left, right = (
                records(db, "SELECT node_id,source_id,state,role FROM assertion_routes WHERE node_id=?", (key,))
                for key in (a, b)
            )
            if not left or not right:
                raise ValueError("Choose two nodes with registered assertion routes")
            shared = records(db, """
                SELECT DISTINCT p.target_node AS id FROM assertion_path_steps p
                JOIN assertion_path_steps q ON p.target_node=q.target_node
                WHERE p.node_id=? AND q.node_id=? ORDER BY p.target_node
            """, (a, b))
        return {"left": left[0], "right": right[0], "shared_path_nodes": shared}


def serve(folder, port):
    atlas = GraphBrowser(folder)
    routes = {"/api/" + name: getattr(atlas, name)
              for name in ("meta", "browse", "resolve", "node", "edges", "coverage", "registry",
                           "release", "provenance", "compare")}

    class Handler(BaseHTTPRequestHandler):
        def send_bytes(self, body, kind, status=200):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, payload, status=200):
            self.send_bytes(json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8", status)

        def do_GET(self):
            actual_port = self.server.server_address[1]
            if self.headers.get("Host") != f"127.0.0.1:{actual_port}":
                self.send_json({"error": "Use the displayed loopback address"}, 403)
                return
            parts = urlsplit(self.path)
            if parts.path in routes:
                try:
                    self.send_json(routes[parts.path](parse_qs(parts.query, max_num_fields=15)))
                except ValueError as exc:
                    self.send_json({"error": str(exc)}, 400)
                return
            if parts.path.startswith("/api/"):
                self.send_json({"error": "Unknown atlas endpoint"}, 404)
                return
            requested = "workbench.html" if parts.path == "/" else unquote(parts.path.lstrip("/"))
            path = (DOCS / requested).resolve()
            if not path.is_relative_to(DOCS) or not path.is_file() or path.suffix not in MEDIA:
                self.send_json({"error": "Page not found"}, 404)
                return
            self.send_bytes(path.read_bytes(), MEDIA[path.suffix] + "; charset=utf-8")

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Open http://127.0.0.1:{server.server_address[1]}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
