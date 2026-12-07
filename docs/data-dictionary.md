# Data dictionary

## Full graph tables

The full v67 graph comes as two SQLite databases with a shared identifier space. Release assets and verification instructions are in the [download and query guide](full-graph.md).

Restored historical snapshots retain their original schema and identifiers. The [historical archive](history.md) lists each snapshot, its table names and counts, and its checksums. Use the version ID and original table when citing a historical record.

| Asset | Table scope |
| --- | --- |
| `atlas-full-core.zip` | `nodes`, `edges`, `sources`, `node_types`, and `edge_types`. |
| `atlas-full-evidence.zip` | Typed evidence metadata and link tables. Join them to the core graph using the release’s shared IDs. |
| `atlas-full-manifest.json` | Files, sizes, checksums, and scope for the downloadable release. |

| Evidence table | What a row represents |
| --- | --- |
| `node_witnesses`, `edge_evidence` | A node's available source coordinates or an ordered evidence occurrence on an edge. |
| `assertion_routes`, `assertion_path_steps` | An assertion's available route status or an ordered graph step within a recorded evidence category. |
| `baseline_evidence_links`, `continuation_links` | A typed evidence relationship with its available source and locator references. |
| `section_evidence_states`, `evidence_gap_dispositions` | A section-level evidence classification or a recorded decision about an evidence gap. |
| `atlas_release_nodes`, `atlas_release_edges`, `atlas_artifact_links` | Part of the network relating releases, curation events and registered artifacts. |

Node and edge IDs are stable identifiers derived from the logged identifiers. The directed relation and its edge type define the meaning of a connection. A provenance connection identifies a source, edition, receipt, or other record. A comparison or derivation records how a conclusion or summary was produced. A support connection carries its recorded evidence scope. Use the evidence role and status alongside the route when judging independent support or unresolved questions.

## Browser case and release tables

| File | Record and connection |
| --- | --- |
| `data/releases.json` | Version identity, evidence-backed parent where available, UTC record time, marker state and counts where reported. |
| `data/nodes.jsonl` | Atlas, cases, claims, evidence, sources, datasets and decisions. The downloaded site graph also includes generated release nodes. |
| `data/edges.jsonl` | Directed connections with a relation, a kind and an optional explanation. The site adds version and parent edges. |
| `data/evidence.jsonl` | Source ID, review release, locator, observation, measured unit, inference unit, scope and data lineage when known. |
| `data/sources.jsonl` | Works and datasets with citation and DOI or ISBN. |
| `data/links.jsonl` | Public publication, dataset, edition and correction links. |
| `data/cases.json` | Question, conclusion, measured quantities and the graph nodes visible in the case view. |
| `data/scope.json` | Upstream coverage and the scope of the candidate. |
| `data/full_graph.json` | Full graph release tag, counts, and asset metadata. |

JSONL files contain one JSON object per line. Join records by `id`, `source_id` or `release_id`. Release IDs have a `release:` prefix in the graph.

## Relations

| Edge kind | Examples | What it records |
| --- | --- | --- |
| Scientific | `supported_by`, `qualified_by`, `based_on` | Scope-limited use of an observation or result. |
| Lineage | `reuses_dataset`, `deposits`, `continues` | Shared data provenance or a documented relationship between checkpoints. |
| Provenance | `locates_in`, `documented_in`, `documented_by` | Which publication, release or passage carries a record. |
| Comparison | `compares_sampling_units` | A scoped contrast of measures or study designs. |
| Decision | `has_decision`, `supersedes_for_comparison` | A review outcome and the prior attribution it revises in its stated scope. |
| Navigation | `has_case`, `examines`, `indexes_release` | How the atlas is organized. |

`physical_pages` and `printed_pages` use separate coordinates. An empty list means the case does not assert that coordinate. An unknown dataset linkage stays empty wherever the release has no established lineage. Shared publication count and independent cohort count are separate measures.

The data checker verifies IDs, endpoint types, topology and locators. Scientific accuracy depends on the cited observations and qualified interpretations.
