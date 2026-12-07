# Methodology

1. **Record sources and claims.** Assign stable identifiers and retain bibliographic references and source locators where available.
2. **Type relationships.** Directed edges encode support, qualification, provenance, and comparison. Evidence records include data lineage and measurement units where established.
3. **Package records.** The current graph and evidence use companion SQLite databases. Historical downloads reconstruct the original SQLite snapshots.
4. **Verify data.** Check counts, edge endpoints, evidence paths, and asset hashes. Restore each snapshot, compare its SHA-256 with the original, and query its nodes and edges.

[Data dictionary](data-dictionary.md) · [Research workflows](research-workflows.md) · [Snapshot verification](data/history-verification.json)
