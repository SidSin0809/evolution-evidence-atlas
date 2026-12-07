# Research workflows

Start the [full graph explorer](full-graph.md) and use the evidence case IDs below to open their source records. Each node receipt exports the release and checkpoint, stable identifiers, available source coordinates, route status, and recorded steps as JSON.

| Question | Starting evidence IDs | What to verify |
| --- | --- | --- |
| Do two publications share observations? | `evidence:suzuki-cohort`, `evidence:good-reuse` | Follow the data links to the underlying observations. Compare recorded route targets, then verify the cohort and accession. An empty intersection leaves the independence question open. |
| What is the unit of inference? | `evidence:martincorena-units`, `evidence:coorens-units` | Distinguish measured pieces or samples from donors or placentas. Check how the observations are nested and which units were used in the analysis. |
| How was a claim revised? | `evidence:cropley-pedigree` | Follow decision and scope relations separately from scientific support. Check the locator, generation, and parent attribution in the underlying record. |
| Are effect measures comparable? | `evidence:lynch-scales` | Check denominators, assay stages, and the scale of each measure before comparing effects. |

## Audit a route

1. Open **Assertion coverage** and select a route state. Inspect the assertion, its source witnesses, and the ordered steps for each evidence category.
2. Read the source at the recorded coordinate where available. Assess scientific support by checking what the source establishes and the relation assigned to it.
3. Use **Evidence registers** to follow an exact record ID into a continuation link, section review, or gap disposition. Preserve the node receipt and verify the archived manifest when citing the route.

## Audit release lineage

Open **Release provenance** to follow a recorded parent, artifact digest, or curation relationship. Inspect the family and parent basis before comparing counts. Inventory differences are displayed for direct parents in the same family. Use the [historical archive](history.md) to restore the original SQLite snapshot and compare the records behind a provenance link.
