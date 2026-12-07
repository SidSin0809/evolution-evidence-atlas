# Full graph downloads

The v0.3.0 release includes the current v67 graph, structured links and evidence, and the provenance graph. The [historical archive](history.md) contains complete original SQLite snapshots and separately registered evidence files.

| Release asset | Content |
| --- | --- |
| **atlas-full-core.zip** | One SQLite database with 473,790 nodes, 4,987,249 directed edges, 331 sources, and the node and edge type dictionaries. |
| **atlas-full-evidence.zip** | One SQLite database with evidence references, continuation links, assertion routes, reading and review registers, public citation pointers, and the version-and-artifact graph. |
| **atlas-full-manifest.json** | Byte sizes, SHA-256 checksums for each ZIP and its database, table row counts, and the upstream checkpoint ID. |

Download the three files from the v0.3.0 release into the same folder. From the repository root, run the following with Python 3.11 or later.

    python full_graph.py verify downloads
    python full_graph.py unpack downloads graph
    python full_graph.py serve graph

Open the displayed loopback address to browse the full graph, inspect evidence registers and route coverage, and follow release or artifact links. The server verifies both database checksums at startup. The [research workflows](research-workflows.md) provide examples. The command line also supports direct queries.

    python full_graph.py lookup graph evidence:good-reuse
    python full_graph.py find graph --type source --limit 25
    python full_graph.py trace graph NODE_ID

Use the ID returned by lookup in place of NODE_ID. The trace shows incoming and outgoing edges, explicit evidence references, registered witnesses, and assertion paths. Use the number in a search or trace result with the after flag for the next page. The SQLite tables support bulk or programmatic queries.

## Joining the databases

- Join edges.source and edges.target to nodes.number. Join edges.type to edge_types.number and nodes.type to node_types.number.
- Join edge_evidence.edge_number to edges.number, and edge_evidence.evidence_id to nodes.id. Each edge evidence occurrence retains its original order.
- Join assertion_routes.node_id, assertion_path_steps.source_node and assertion_path_steps.target_node to nodes.id. A route preserves the registered evidence category and steps, including qualifiers and documentary relations.
- Join continuation_links.link_id to nodes.id and its source and target source IDs to sources.id. Baseline evidence links additionally connect explicit edges and evidence nodes.
- Join node_witnesses.node_id to nodes.id for available coordinates, opaque artifact IDs and public citation URLs. Join atlas_release_edges endpoints to atlas_release_nodes.id. Use atlas_release_nodes.release_id with the browser release catalog where that ID is present.

Public IDs derive from the original stable keys. Numeric node and edge numbers are snapshot-local join keys. The evidence export retains one row for each referenced ledger record. It carries typed relations, available structured coordinates, counts, statuses and bibliographic identifiers. The local research atlas carries the underlying passages, media, paths and detailed notes. A graph edge records its stated relation and scope. Documentary, historical, scientific and comparison relations have distinct meanings.

See the [data dictionary](data-dictionary.md) and the [asset manifest](data/full_graph.json).
