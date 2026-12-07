# Download and restore historical graphs

The v0.3.1 atlas packages 77 versioned SQLite graphs and the editorial SQLite layer as redacted distribution copies. It also includes the legacy CSV graph and evidence registers. The version catalog includes scoped releases without SQLite snapshots.

For a release-specific query, restore the corresponding SQLite snapshot. Use the [current graph](full-graph.md) to run the browser workbench.

## Restore one snapshot

Download `atlas-history-manifest.json` and `atlas-history-index.zip` into a folder named `downloads`. Run these commands from the repository root with Python 3.11 or later. Substitute the exact release ID from the list.

    python history.py list downloads
    python history.py files downloads RELEASE_ID

Download the data parts returned by the second command into the same folder. Restore to a new file. The command checks the complete reconstructed database against the distribution SHA-256.

    python history.py restore downloads RELEASE_ID restored.sqlite3
    python history.py trace restored.sqlite3 ORIGINAL_NODE_ID

Use any SQLite client to query the native tables. Each snapshot uses its original graph IDs. The trace reports the corresponding opaque node ID for lookup in the current browser if that node is present there. Cite the release and identifier namespace with a result.

## Verify or retrieve evidence

Download all listed parts and `atlas-history-evidence.zip` to verify the complete asset set. Add `--replay RELEASE_ID` to verify a reconstructed database without writing it to disk. Pass that flag several times to verify multiple releases.

    python history.py verify downloads
    python history.py evidence downloads RELEASE_ID
    python history.py extract-evidence downloads REGISTERED_PATH restored-evidence.csv

Use `legacy-evidence-network` as the release ID to list the legacy CSV graph files.

Snapshots in each archive group reuse identical 4 KiB pages. The index provides ordered page maps, database sizes, and frame addresses. The evidence ZIP records distribution paths, version bindings, and SHA-256 digests. When a payload changed for distribution, its registry entry also records the archival digest referenced by the SQLite graph. The [asset and snapshot manifest](data/history.json) lists every part and its checksum.

The [verification report](data/history-verification.json) lists the archival and distribution SHA-256 values and the SQLite query results for all 78 snapshots.
