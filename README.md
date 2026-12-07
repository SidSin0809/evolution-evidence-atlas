# Evolution Evidence Atlas

Evolution Evidence Atlas connects claims, sources, and evidence in research on evolution and development.

- [Browse evidence cases and version history](docs/index.html).
- [Download the current graph](docs/full-graph.md) for 473,790 nodes, 4,987,249 directed edges, and 331 sources.
- [Restore historical snapshots](docs/history.md) and retrieve their evidence files. See the [78-snapshot verification report](docs/data/history-verification.json).

To open the full graph explorer, put the three `atlas-full-*` assets in `downloads` and run these commands with Python 3.11 or later.

```sh
python full_graph.py unpack downloads graph
python full_graph.py serve graph
```

See the [methodology](docs/methods.md), [data dictionary](docs/data-dictionary.md), [citation](CITATION.cff), and [release notes](RELEASE_NOTES.md).
