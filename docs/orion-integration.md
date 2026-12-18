# ORION → ViaDrug integration

## Architecture

The Neon production database now contains a separate `viadrug_orion` schema.
The existing `public.ingredients` and `public.ingredient_details` tables remain
the ViaDrug content source. ORION's discovery and evidence records are stored
separately and linked by the exact PubChem CID.

## Import

Use `scripts/orion_to_neon.py` with a JSON file mapping exact ingredient names
to PubChem CIDs. Never use fuzzy name matching.

Example mapping file:

```json
{
  "AMOXICILLIN": "33613"
}
```

Dry-run first:

```bash
python scripts/orion_to_neon.py /path/to/orion/exports \
  --cid-map config/orion_cid_map.json
```

Commit provenance and evidence rows only:

```bash
export VIADRUG_DATABASE_URL='postgresql://...'
python scripts/orion_to_neon.py /path/to/orion/exports \
  --cid-map config/orion_cid_map.json --commit
```

The importer does not create field drafts and never updates `public.ingredient_details`.
Every source enters Neon with `rights_review_status='unreviewed'` and
`commercial_publication_allowed=false`, even when the ORION report's own rights
gate says allow. A human must review the actual license and record the decision.

Quoted claim text is withheld unless ORION explicitly marks commercial reuse
as allowed. Computational-only and mixed computational evidence cannot become
supporting evidence through this importer.

## Review and publication

1. Review the source rights and metadata.
2. Curate and accept the evidence record.
3. Create a field draft using the exact CID and an explicit field key.
4. Link accepted evidence using `draft_evidence`.
5. Verify the field mapping in `field_registry`. All mappings are disabled by
   default. The `chembl_*` columns are intentionally not in the literature
   publication allowlist.
6. Review the draft with `viadrug_orion.review_field_draft`.
7. Publish only with `viadrug_orion.publish_field_draft`.

The database publication function requires a verified and enabled field map,
an approved draft, at least one accepted supporting non-computational evidence
record, and a source explicitly cleared for commercial publication. It also
uses optimistic concurrency: if the current public field no longer matches the
draft's captured `base_value`, the draft becomes `stale` instead of overwriting
a newer value.

Use `viadrug_orion.rollback_field_release` to roll back a release. Rollback is
refused if the public field no longer equals the value written by that release.

## Public API and UI

The active ingredient endpoint returns `orion_evidence` citations only for
published releases with a verified enabled field mapping and commercially
cleared sources. It returns a curated `evidence_summary`, not source quotation
text, and supplies safe DOI / PubMed / PMC links. The frontend renders these
citations in the Active Ingredient page.

## Current safety state

- Seven candidate literature fields are registered.
- Every field is `proposed` and `publish_enabled=false`.
- No evidence records or drafts were imported by the migration.
- No production `ingredient_details` values were changed by the migration.
- The ChEMBL-specific fields remain excluded from literature publication.
- The importer defaults to dry-run and requires an explicit exact CID map.

## Verification

The SQL review, publish, and rollback functions were exercised on a disposable
Neon branch. The test covered successful publish followed by rollback,
computational-only evidence rejection, and stale-draft protection. The test
branch was deleted after verification.
