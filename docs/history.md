# Download and restore historical graphs

The v0.3.0 atlas packages all 77 versioned SQLite graphs and the editorial SQLite layer. It also carries the legacy CSV graph, evidence payloads registered by graph databases, and named version manifests, synthesis, coverage, and route registers. The version catalog separately lists scoped releases that have no SQLite snapshot.

The archive keeps original node bodies, edge records, evidence links, tables, indexes, and other SQLite contents. It preserves original embedded metadata and any embedded passages. Use the compact [current graph](full-graph.md) for the browser workbench and the original snapshot for release-specific audit or analysis. Source books and PDFs are outside this archive.

## Restore one snapshot

Download `atlas-history-manifest.json` and `atlas-history-index.zip` into a folder named `downloads`. Run these commands from the repository root with Python 3.11 or later. Substitute the exact release ID from the list.

    python history.py list downloads
    python history.py files downloads RELEASE_ID

Download the data parts returned by the second command into the same folder. Restore to a new file. The command checks the complete reconstructed database against the recorded SHA-256.

    python history.py restore downloads RELEASE_ID restored.sqlite3
    python history.py trace restored.sqlite3 ORIGINAL_NODE_ID

Use any SQLite client to query the native tables. Each snapshot uses its original graph IDs. The trace reports the corresponding opaque node ID for lookup in the current browser if that node is present there. Cite the release and identifier namespace with a result.

## Verify or retrieve evidence

Download all listed parts and `atlas-history-evidence.zip` to verify the complete asset set. Add `--replay RELEASE_ID` to verify a reconstructed database without writing it to disk. Pass that flag several times to verify multiple releases.

    python history.py verify downloads
    python history.py evidence downloads RELEASE_ID
    python history.py extract-evidence downloads REGISTERED_PATH restored-evidence.csv

Use `legacy-evidence-network` as the release ID to list the legacy CSV graph files.

Snapshots in each archive group reuse identical 4 KiB pages. The index provides ordered page maps, original database sizes, and frame addresses. The evidence ZIP carries a registry of original relative paths, version bindings, and content digests. The [asset and snapshot manifest](data/history.json) lists every part and its checksum.

The [verification report](data/history-verification.json) lists the original and restored SHA-256 values and the observed SQLite node and edge counts for every snapshot.
