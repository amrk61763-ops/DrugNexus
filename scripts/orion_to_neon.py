#!/usr/bin/env python3
"""Import ORION reports into viadrug_orion provenance tables only.

This importer never writes public.ingredient_details. It requires an explicit
PubChem CID mapping and defaults to dry-run. Source rights are always left
unreviewed in Neon even when ORION's report marks a source as allowed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

try:
    import psycopg2
    from psycopg2.extras import Json
except ImportError:  # pragma: no cover - exercised only in live import mode
    psycopg2 = None
    Json = None

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from orion_report_utils import (  # noqa: E402
    discover_report_files,
    iter_statements,
    load_report,
    rights_decision,
    source_index,
    validate_report,
)

FIELD_ALLOWLIST = {
    "pharmacology", "pharmacodynamics", "drug_indication", "half_life",
    "livertox_summary", "toxicological_info", "hazards_summary",
}


def stable_key(*parts: object) -> str:
    raw = "|".join("" if part is None else str(part) for part in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def normalize_method_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return sorted({str(item).strip().lower() for item in value if str(item).strip()})


def load_cid_map(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    mapping = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(mapping, dict):
        raise ValueError("CID map must be a JSON object: exact ingredient name -> PubChem CID")
    clean: dict[str, str] = {}
    for ingredient, cid in mapping.items():
        name, value = str(ingredient).strip().casefold(), str(cid).strip()
        if not name or not value.isdigit():
            raise ValueError(f"Invalid CID mapping for {ingredient!r}: {cid!r}")
        if name in clean and clean[name] != value:
            raise ValueError(f"Conflicting CID mapping for {ingredient!r}")
        clean[name] = value
    return clean


def prepare_report(path: Path, cid_map: dict[str, str], explicit_cid: str | None) -> dict[str, Any]:
    report = load_report(path)
    issues = validate_report(report, str(path))
    errors = [item for item in issues if item["severity"] == "error"]
    if errors:
        raise ValueError("; ".join(item["message"] for item in errors[:5]))

    request = report.get("request") or {}
    ingredient = str(request.get("ingredient") or "").strip()
    field_key = str(request.get("field_key") or "").strip()
    if field_key not in FIELD_ALLOWLIST:
        raise ValueError(f"Field key {field_key!r} is not in the conservative ORION field allowlist")

    cid = explicit_cid or cid_map.get(ingredient.casefold())
    if not cid or not str(cid).isdigit():
        raise ValueError(
            f"No exact PubChem CID mapping for {ingredient!r}. "
            "Add it to the mapping JSON or pass --pubchem-cid after verifying identity."
        )

    sources = source_index(report)
    statements = []
    for statement, _point, _tier in iter_statements(report):
        source_id = str(statement.get("source_id") or "")
        if not source_id:
            raise ValueError("Evidence record is missing source_id")
        source = sources.get(source_id) or {
            "source_id": source_id,
            "doi": statement.get("doi"),
            "pmid": statement.get("pmid"),
            "pmcid": statement.get("pmcid"),
            "title": statement.get("title"),
            "authors": statement.get("authors"),
            "year": statement.get("year"),
            "links": statement.get("links") or {},
            "license": statement.get("license") or {},
        }
        decision = rights_decision(source, statement)
        license_data = source.get("license") or statement.get("license") or {}
        methods = normalize_method_list(statement.get("evidence_methods"))
        groups = normalize_method_list(statement.get("evidence_method_groups"))
        role = str(statement.get("role") or "context_limited").strip().lower()
        if role not in {"supporting", "contrasting", "context_limited"}:
            role = "context_limited"
        if "computational" in groups and role == "supporting":
            role = "context_limited"
        if "computational" in groups and "experimental" in groups and role == "supporting":
            role = "context_limited"

        # No verbatim source text is copied unless the report's rights gate
        # explicitly says commercial reuse is allowed. A separate human review
        # is still required before the source is marked commercially eligible.
        text_allowed = decision == "allow"
        statement_text = statement.get("text") if text_allowed else "[WITHHELD: source text not cleared for commercial reuse]"
        summary = statement.get("evidence_summary") or statement.get("summary")
        links = source.get("links") or {}
        source_url = source.get("link") or links.get("doi") or links.get("pmc") or links.get("pubmed")
        if not source_url and source.get("doi"):
            source_url = "https://doi.org/" + str(source["doi"]).removeprefix("https://doi.org/").removeprefix("doi:")
        if not source_url and source.get("pmid"):
            source_url = f"https://pubmed.ncbi.nlm.nih.gov/{source['pmid']}/"

        source_key = stable_key("orion-source", source_id)
        evidence_key = stable_key(
            "orion-evidence", statement.get("evidence_id") or statement.get("claim_id"),
            source_id, cid, field_key, statement.get("text"),
        )
        statements.append({
            "source_key": source_key,
            "source_id": source_id,
            "source": source,
            "source_url": source_url,
            "license_data": license_data,
            "rights_decision": decision,
            "evidence_key": evidence_key,
            "statement": statement,
            "statement_text": statement_text,
            "evidence_summary": summary,
            "methods": methods,
            "groups": groups,
            "role": role,
            "content_withheld": not text_allowed,
        })

    return {
        "path": str(path),
        "ingredient": ingredient,
        "pubchem_cid": str(cid),
        "field_key": field_key,
        "run_id": report.get("run_id"),
        "status": report.get("status"),
        "sources": statements,
        "warnings": [item for item in issues if item["severity"] == "warning"],
    }


def import_one(cur, prepared: dict[str, Any]) -> dict[str, int]:
    from uuid import uuid4

    batch_id = str(uuid4())
    cur.execute(
        """INSERT INTO viadrug_orion.import_batches
           (batch_id,idempotency_key,orion_run_id,report_uri,status,created_by,metadata)
           VALUES (%s,%s,%s,%s,'staged','orion-importer',%s)
           ON CONFLICT (idempotency_key) DO NOTHING
           RETURNING batch_id""",
        (
            batch_id,
            stable_key("orion-batch", prepared["run_id"], prepared["pubchem_cid"], prepared["field_key"], prepared["path"]),
            prepared["run_id"],
            prepared["path"],
            Json({"report_status": prepared["status"], "warning_count": len(prepared["warnings"])}),
        ),
    )
    inserted = cur.fetchone()
    if not inserted:
        return {"sources": 0, "evidence": 0, "duplicate_batch": 1}
    batch_id = str(inserted[0])

    source_ids: dict[str, str] = {}
    evidence_count = 0
    for item in prepared["sources"]:
        source = item["source"]
        license_data = item["license_data"]
        links = source.get("links") or {}
        source_id = source_ids.get(item["source_key"])
        if source_id is None:
            cur.execute(
                """INSERT INTO viadrug_orion.sources
                   (source_key,source_type,title,authors,journal,publication_year,doi,pmid,pmcid,url,
                    license_code,license_url,rights_review_status,commercial_publication_allowed,
                    rights_notes,metadata,first_seen_batch_id)
                   VALUES (%s,'research_article',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'unreviewed',false,%s,%s,%s)
                   ON CONFLICT (source_key) DO UPDATE SET
                     title=COALESCE(EXCLUDED.title,viadrug_orion.sources.title),
                     doi=COALESCE(EXCLUDED.doi,viadrug_orion.sources.doi),
                     pmid=COALESCE(EXCLUDED.pmid,viadrug_orion.sources.pmid),
                     pmcid=COALESCE(EXCLUDED.pmcid,viadrug_orion.sources.pmcid),
                     url=COALESCE(EXCLUDED.url,viadrug_orion.sources.url),
                     metadata=viadrug_orion.sources.metadata || EXCLUDED.metadata
                   RETURNING source_id""",
                (
                    item["source_key"], source.get("title") or item["source_id"],
                    source.get("authors"), source.get("journal"),
                    int(source.get("year")) if str(source.get("year") or "").isdigit() else None,
                    source.get("doi"), source.get("pmid"), source.get("pmcid"),
                    item["source_url"], license_data.get("license_id") or license_data.get("license"),
                    license_data.get("license_url"), license_data.get("reason"),
                    Json({"orion_source_id": item["source_id"], "links": links,
                          "orion_rights_decision": item["rights_decision"]}),
                    batch_id,
                ),
            )
            source_id = str(cur.fetchone()[0])
            source_ids[item["source_key"]] = source_id

        statement = item["statement"]
        cur.execute(
            """INSERT INTO viadrug_orion.evidence_records
               (idempotency_key,batch_id,source_id,ingredient_pubchem_cid,field_key_hint,
                claim_text,evidence_summary,paper_study_class,evidence_methods,evidence_method_groups,
                method_attributions,evidence_role,confidence,population_or_model,endpoints,limitations,
                source_locator,curator_status)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'unreviewed')
               ON CONFLICT (idempotency_key) DO NOTHING""",
            (
                item["evidence_key"], batch_id, source_id, prepared["pubchem_cid"],
                prepared["field_key"], item["statement_text"], item["evidence_summary"],
                statement.get("paper_study_class") or statement.get("study_class"),
                item["methods"], item["groups"],
                Json(statement.get("method_attributions") or []), item["role"],
                statement.get("confidence"), statement.get("population_or_model"),
                Json(statement.get("endpoints") or []), statement.get("limitations"),
                statement.get("section") or statement.get("source_locator"),
            ),
        )
        evidence_count += cur.rowcount
    return {"sources": len(source_ids), "evidence": evidence_count, "duplicate_batch": 0}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="ORION report JSON or directory")
    parser.add_argument("--cid-map", type=Path, help="JSON exact ingredient name to PubChem CID mapping")
    parser.add_argument("--pubchem-cid", help="Explicit verified PubChem CID for a single report")
    parser.add_argument("--database-url", default=os.getenv("VIADRUG_DATABASE_URL") or os.getenv("DATABASE_URL"))
    parser.add_argument("--commit", action="store_true", help="Write provenance/evidence rows to viadrug_orion only")
    args = parser.parse_args()

    files = discover_report_files(Path(args.path))
    if not files:
        parser.error("No ORION JSON reports found")
    cid_map = load_cid_map(args.cid_map)
    prepared = []
    for path in files:
        prepared.append(prepare_report(path, cid_map, args.pubchem_cid))

    summary = {
        "status": "dry_run_only" if not args.commit else "ready_to_stage",
        "reports": len(prepared),
        "sources_seen": sum(len(x["sources"]) for x in prepared),
        "evidence_seen": sum(len(x["sources"]) for x in prepared),
        "unreviewed_rights_default": True,
        "publication_enabled": False,
        "reports_detail": [
            {"file": x["path"], "ingredient": x["ingredient"], "pubchem_cid": x["pubchem_cid"],
             "field_key": x["field_key"], "report_status": x["status"],
             "sources_and_claims": len(x["sources"]), "warnings": len(x["warnings"])}
            for x in prepared
        ],
    }
    if not args.commit:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    if not args.database_url:
        parser.error("Set VIADRUG_DATABASE_URL or pass --database-url")
    if psycopg2 is None:
        parser.error("Install psycopg2-binary before committing")
    with psycopg2.connect(args.database_url) as conn:
        with conn.cursor() as cur:
            for item in prepared:
                counts = import_one(cur, item)
                print(json.dumps({"file": item["path"], **counts}, ensure_ascii=False))
    summary["status"] = "staged"
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
