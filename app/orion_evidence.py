"""Read published, rights-cleared ORION evidence for active-ingredient pages."""
from urllib.parse import quote, urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .orion_models import (
    OrionDraftEvidence,
    OrionEvidenceRecord,
    OrionFieldDraft,
    OrionFieldRegistry,
    OrionFieldRelease,
    OrionSource,
)


def safe_public_source_url(
    candidate: str | None,
    doi: str | None = None,
    pmid: str | None = None,
    pmcid: str | None = None,
) -> str | None:
    """Return only an absolute HTTP(S) link, with trusted identifier fallbacks."""
    if candidate:
        try:
            parsed = urlsplit(candidate.strip())
            if (
                parsed.scheme.lower() in {"http", "https"}
                and parsed.netloc
                and not parsed.username
                and not parsed.password
            ):
                return candidate.strip()
        except ValueError:
            pass

    if doi:
        clean_doi = doi.strip()
        for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
            if clean_doi.lower().startswith(prefix):
                clean_doi = clean_doi[len(prefix):]
                break
        if clean_doi:
            return "https://doi.org/" + quote(clean_doi, safe="/")
    if pmid and pmid.strip().isdigit():
        return f"https://pubmed.ncbi.nlm.nih.gov/{pmid.strip()}/"
    if pmcid:
        clean_pmcid = pmcid.strip().upper()
        if clean_pmcid.startswith("PMC") and clean_pmcid[3:].isdigit():
            return f"https://pmc.ncbi.nlm.nih.gov/articles/{clean_pmcid}/"
    return None


def _json_list(value: object) -> list:
    return value if isinstance(value, list) else []


async def fetch_published_orion_evidence(
    db: AsyncSession,
    pubchem_cid: str,
) -> list[dict]:
    """Fetch only citations attached to successfully published field releases.

    Direct claim_text is deliberately not returned because it may contain source
    wording. Only evidence_summary, which is intended to be a curated paraphrase,
    is exposed to the public page.
    """
    stmt = (
        select(
            OrionEvidenceRecord,
            OrionSource,
            OrionFieldDraft,
            OrionDraftEvidence,
            OrionFieldRegistry,
            OrionFieldRelease,
        )
        .join(
            OrionSource,
            OrionSource.source_id == OrionEvidenceRecord.source_id,
        )
        .join(
            OrionDraftEvidence,
            OrionDraftEvidence.evidence_id == OrionEvidenceRecord.evidence_id,
        )
        .join(
            OrionFieldDraft,
            OrionFieldDraft.draft_id == OrionDraftEvidence.draft_id,
        )
        .join(
            OrionFieldRelease,
            OrionFieldRelease.draft_id == OrionFieldDraft.draft_id,
        )
        .join(
            OrionFieldRegistry,
            OrionFieldRegistry.field_key == OrionFieldRelease.field_key,
        )
        .where(
            OrionEvidenceRecord.ingredient_pubchem_cid == pubchem_cid,
            OrionEvidenceRecord.curator_status == "accepted",
            OrionFieldDraft.status == "published",
            OrionFieldRelease.status == "published",
            OrionFieldRegistry.mapping_status == "verified",
            OrionFieldRegistry.publish_enabled.is_(True),
            OrionSource.rights_review_status == "allowed",
            OrionSource.commercial_publication_allowed.is_(True),
        )
        .order_by(
            OrionFieldRelease.published_at.desc(),
            OrionEvidenceRecord.created_at.desc(),
        )
    )
    result = await db.execute(stmt)

    citations: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for evidence, source, draft, link, registry, release in result.all():
        identity = (str(evidence.evidence_id), release.field_key)
        if identity in seen:
            continue
        seen.add(identity)
        citations.append(
            {
                "evidence_id": str(evidence.evidence_id),
                "field_key": release.field_key,
                "claim_summary": (
                    evidence.evidence_summary[:600]
                    if evidence.evidence_summary
                    else None
                ),
                "paper_study_class": evidence.paper_study_class,
                "evidence_methods": list(evidence.evidence_methods or []),
                "evidence_method_groups": list(evidence.evidence_method_groups or []),
                "method_attributions": _json_list(evidence.method_attributions),
                "evidence_role": evidence.evidence_role,
                "relationship": link.relationship,
                "confidence": (
                    float(evidence.confidence)
                    if evidence.confidence is not None
                    else None
                ),
                "source": {
                    "title": source.title,
                    "doi": source.doi,
                    "pmid": source.pmid,
                    "pmcid": source.pmcid,
                    "publication_year": source.publication_year,
                    "url": safe_public_source_url(
                        source.url, source.doi, source.pmid, source.pmcid
                    ),
                    "license_code": source.license_code,
                },
            }
        )
    return citations
