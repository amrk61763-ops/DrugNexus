# -*- coding: utf-8 -*-
"""
شكل الرد (response) الخاص بـendpoint تفاصيل المادة الفعالة - كل الحقول
اللي جبناها من PubChem و ChEMBL (جدول ingredient_details)، بالإضافة لقائمة
الأسماء التجارية اللي بتستخدم المادة دي.
"""

from pydantic import BaseModel, Field


class TradeNameUsingIngredient(BaseModel):
    trade_name: str
    manufacturer: str | None


class DrugInteraction(BaseModel):
    """تفاعل دوائي واحد مسجل ضد المادة الفعالة."""
    interaction_type: str | None = None
    interacting_class_name: str | None = None
    interacting_drug_name: str | None = None
    interacting_drug_pubchem_cid: str | None = None
    severity: str | None = None
    mechanism_description: str | None = None


class ReceptorStructure(BaseModel):
    pdb_id: str
    receptor_file_name: str
    resolution: str | None
    experiment_method: str | None
    download_url: str | None


class EvidenceSource(BaseModel):
    title: str
    doi: str | None = None
    pmid: str | None = None
    pmcid: str | None = None
    publication_year: int | None = None
    url: str | None = None
    license_code: str | None = None


class EvidenceCitation(BaseModel):
    evidence_id: str
    field_key: str
    claim_summary: str | None = None
    paper_study_class: str | None = None
    evidence_methods: list[str] = Field(default_factory=list)
    evidence_method_groups: list[str] = Field(default_factory=list)
    method_attributions: list = Field(default_factory=list)
    evidence_role: str
    relationship: str
    confidence: float | None = None
    source: EvidenceSource


class ActiveIngredientResponse(BaseModel):
    pubchem_cid: str
    chembl_id: str | None
    display_name: str

    molecular_formula: str | None
    drug_indication: str | None
    livertox_summary: str | None
    pharmacology: str | None
    mesh_classification: str | None
    pharmacodynamics: str | None
    half_life: str | None
    toxicological_info: str | None
    hazards_summary: str | None

    chembl_mechanism_of_action: str | None
    chembl_molecular_mechanism: str | None
    chembl_binding_site_comment: str | None
    chembl_target_id: str | None
    chembl_target_name: str | None
    chembl_target_type: str | None

    used_in: list[TradeNameUsingIngredient]
    interactions: list[DrugInteraction] = Field(default_factory=list)
    pdb_structures: list[ReceptorStructure]\n    orion_evidence: list[EvidenceCitation] = Field(default_factory=list)


class IngredientSearchResult(BaseModel):
    """نتيجة خفيفة لاقتراحات البحث اللحظي عن المادة الفعالة."""
    display_name: str
    pubchem_cid: str
    molecular_formula: str | None = None
