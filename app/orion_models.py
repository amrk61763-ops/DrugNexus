"""Read-only SQLAlchemy mappings for the ORION evidence registry.

The authoritative DDL lives in Neon under the viadrug_orion schema.
These models intentionally do not create or migrate tables.
"""
from uuid import UUID as PyUUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class OrionSource(Base):
    __tablename__ = "sources"
    __table_args__ = {"schema": "viadrug_orion"}

    source_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    doi: Mapped[str | None] = mapped_column(Text)
    pmid: Mapped[str | None] = mapped_column(Text)
    pmcid: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    publication_year: Mapped[int | None]
    license_code: Mapped[str | None] = mapped_column(Text)
    rights_review_status: Mapped[str] = mapped_column(Text)
    commercial_publication_allowed: Mapped[bool] = mapped_column(Boolean)


class OrionEvidenceRecord(Base):
    __tablename__ = "evidence_records"
    __table_args__ = {"schema": "viadrug_orion"}

    evidence_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    source_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("viadrug_orion.sources.source_id")
    )
    ingredient_pubchem_cid: Mapped[str] = mapped_column(Text)
    claim_text: Mapped[str] = mapped_column(Text)
    evidence_summary: Mapped[str | None] = mapped_column(Text)
    paper_study_class: Mapped[str | None] = mapped_column(Text)
    evidence_methods: Mapped[list[str]] = mapped_column(ARRAY(Text))
    evidence_method_groups: Mapped[list[str]] = mapped_column(ARRAY(Text))
    method_attributions: Mapped[dict | list] = mapped_column(JSONB)
    evidence_role: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Numeric(4, 3))
    curator_status: Mapped[str] = mapped_column(Text)


class OrionFieldRegistry(Base):
    __tablename__ = "field_registry"
    __table_args__ = {"schema": "viadrug_orion"}

    field_key: Mapped[str] = mapped_column(Text, primary_key=True)
    mapping_status: Mapped[str] = mapped_column(Text)
    publish_enabled: Mapped[bool] = mapped_column(Boolean)


class OrionFieldDraft(Base):
    __tablename__ = "field_drafts"
    __table_args__ = {"schema": "viadrug_orion"}

    draft_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    ingredient_pubchem_cid: Mapped[str] = mapped_column(Text)
    field_key: Mapped[str] = mapped_column(
        Text, ForeignKey("viadrug_orion.field_registry.field_key")
    )
    status: Mapped[str] = mapped_column(Text)


class OrionDraftEvidence(Base):
    __tablename__ = "draft_evidence"
    __table_args__ = {"schema": "viadrug_orion"}

    draft_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("viadrug_orion.field_drafts.draft_id"), primary_key=True
    )
    evidence_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("viadrug_orion.evidence_records.evidence_id"),
        primary_key=True,
    )
    relationship: Mapped[str] = mapped_column(Text)


class OrionFieldRelease(Base):
    __tablename__ = "field_releases"
    __table_args__ = {"schema": "viadrug_orion"}

    release_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    draft_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("viadrug_orion.field_drafts.draft_id")
    )
    ingredient_pubchem_cid: Mapped[str] = mapped_column(Text)
    field_key: Mapped[str] = mapped_column(
        Text, ForeignKey("viadrug_orion.field_registry.field_key")
    )
    status: Mapped[str] = mapped_column(Text)
    published_at: Mapped[object] = mapped_column(DateTime(timezone=True))
