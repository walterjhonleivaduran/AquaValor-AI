from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Domain(StrEnum):
    tech = "tech"
    econ = "econ"


class Method(StrEnum):
    lexical = "lexical"
    semantic = "semantic"
    graph = "graph"
    sql = "sql"


class DocumentRecord(Contract):
    document_id: str
    domain: Domain
    title: str
    authors: str | None = None
    year: int | None = None
    source_url: HttpUrl
    doi: str | None = None
    original_path: str
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    format: str
    language: str | None = None
    license: str
    active: bool
    corpus_version: str
    accessed_at: str | None = None
    route: str | None = None
    grade: str | None = None
    exclusion_reason: str | None = None


class ChunkRecord(Contract):
    chunk_id: str
    doc_id: str
    locator: str
    page_start: int | None = None
    page_end: int | None = None
    offset: int = 0
    lang: str
    original_span: str
    clean_text: str
    lexical_tokens: list[str]
    protected_spans: list[str] = Field(default_factory=list)
    corpus_version: str
    flags: list[str] = Field(default_factory=list)


class Observation(Contract):
    observation_id: str
    evidence_id: str
    variable: str
    raw_value: str
    value: float | None = None
    interval: tuple[float, float] | None = None
    unit: str | None = None
    basis: str | None = None
    method: str | None = None
    species: str | None = None
    fraction: str | None = None
    state: str | None = None
    scale: str | None = None
    date: str | None = None
    currency: str | None = None
    market: str | None = None
    grade: str | None = None


class EntityRecord(Contract):
    entity_id: str
    category: str
    original: str
    aliases: list[str] = Field(default_factory=list)
    language: str


class RelationRecord(Contract):
    relation_id: str
    source_entity_id: str
    predicate: str
    target_entity_id: str
    evidence_id: str
    polarity: Literal["affirmed", "negated", "uncertain"]
    span: str
    conditions: str | None = None
    scale: str | None = None


class ProfileValue(Contract):
    value: str | float | None = None
    origin: Literal["explicit", "inferred", "unknown"] = "unknown"
    span: str | None = None


class UserProfile(Contract):
    species: ProfileValue = Field(default_factory=ProfileValue)
    fraction: ProfileValue = Field(default_factory=ProfileValue)
    state: ProfileValue = Field(default_factory=ProfileValue)
    quantity_value: ProfileValue = Field(default_factory=ProfileValue)
    quantity_unit: ProfileValue = Field(default_factory=ProfileValue)
    frequency: ProfileValue = Field(default_factory=ProfileValue)
    location: ProfileValue = Field(default_factory=ProfileValue)
    equipment: ProfileValue = Field(default_factory=ProfileValue)
    scale: ProfileValue = Field(default_factory=ProfileValue)
    budget: ProfileValue = Field(default_factory=ProfileValue)
    currency: ProfileValue = Field(default_factory=ProfileValue)
    goal: ProfileValue = Field(default_factory=ProfileValue)
    constraints: ProfileValue = Field(default_factory=ProfileValue)
    business_goal: ProfileValue = Field(default_factory=ProfileValue)
    available_equipment: list[ProfileValue] = Field(default_factory=list)
    unavailable_equipment: list[ProfileValue] = Field(default_factory=list)


Route = Literal["tilapia", "anchoveta", "atun"]
Aspect = Literal["process", "equipment", "parameters", "options", "buyers", "recommend",
                 "quantity", "resources", "quality", "investment", "profitability", "novel", "trade"]


class TradeParams(Contract):
    hs: Literal["350300", "350400", "283526"]
    start: str = Field(default="2024-01", pattern=r"^(?:202[0-9])-(0[1-9]|1[0-2])$")
    end: str = Field(default="2025-12", pattern=r"^(?:202[0-9])-(0[1-9]|1[0-2])$")
    limit: int = Field(default=12, ge=1, le=50)

    @model_validator(mode="after")
    def chronological(self):
        if self.start > self.end:
            raise ValueError("start debe preceder a end")
        return self


class RetrievalPlan(Contract):
    query: str = Field(min_length=1, max_length=2000)
    intent: Literal["technical", "commercial", "mixed", "unknown"]
    domains: list[Domain] = Field(min_length=1, max_length=2)
    methods: list[Method] = Field(min_length=1, max_length=4)
    top_k: int = Field(default=5, ge=1, le=10)
    filters: list[Route] = Field(default_factory=list, max_length=3)
    allowed_operation: Literal["trade_series"] | None = None
    sql_params: TradeParams | None = None
    clarification: str | None = None
    reason: str
    retry: int = Field(default=0, ge=0, le=2)
    aspects: list[Aspect] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_plan(self):
        if len(set(self.domains)) != len(self.domains) or len(set(self.methods)) != len(self.methods):
            raise ValueError("dominios y métodos deben ser únicos")
        if (Method.sql in self.methods) != bool(self.allowed_operation and self.sql_params):
            raise ValueError("SQL exige una operación y parámetros del catálogo")
        if Method.sql in self.methods and Domain.econ not in self.domains:
            raise ValueError("El catálogo SQL pertenece al dominio económico")
        return self


class EvidenceRecord(Contract):
    evidence_id: str
    domain: Domain
    kind: Literal["chunk", "relation", "sql"]
    doc_id: str
    chunk_id: str | None = None
    locator: str
    span: str
    title: str
    url: HttpUrl
    alternate_url: HttpUrl | None = None
    corpus_version: str
    route: Route | None = None
    product: str | None = None
    grade: str | None = None
    scale: str | None = None
    score: float | None = None
    ranks: dict[str, int] = Field(default_factory=dict)
    method_scores: dict[str, float] = Field(default_factory=dict)
    flags: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    authors: str | None = None
    year: int | None = None
    doi: str | None = None
    source_format: str | None = None
    publication: str | None = None
    document_type: str | None = None
    original_span: str | None = None


class RouteAssessment(Contract):
    route_id: Route
    eligibility: Literal["compatible", "conditional", "incompatible", "unknown"]
    criteria: dict[str, float | None]
    weights: dict[str, float]
    score: float | None
    coverage: float
    technical_status: str
    commercial_status: str
    economic_status: str
    missing_inputs: list[str]
    evidence_ids: list[str]
    reasons: list[str]


class Claim(Contract):
    text: str = Field(min_length=1, max_length=600)
    evidence_ids: list[str] = Field(min_length=1, max_length=6)
    kind: Literal["process", "equipment", "outcome", "application", "market", "excerpt"] = "excerpt"


class EvidenceNote(Contract):
    text: str
    evidence_ids: list[str] = Field(default_factory=list)


class AnswerOption(Contract):
    title: str
    option_id: str | None = None
    route_id: Route | None = None
    product: str | None = None
    technology: str | None = None
    scale: str | None = None
    steps: list[str] = Field(default_factory=list)
    applications: list[EvidenceNote] = Field(default_factory=list)
    details: list[EvidenceNote] = Field(default_factory=list)
    assessment: RouteAssessment | None = None
    reuse: list[str] = Field(default_factory=list)
    verify_equipment: list[str] = Field(default_factory=list)
    acquire: list[str] = Field(default_factory=list)
    description: str
    evidence_ids: list[str] = Field(min_length=1, max_length=6)
    equipment: list[str] = Field(default_factory=list)
    conditions: str | None = None
    suitability: str | None = None


class AnswerAspect(Contract):
    intent: Aspect
    status: Literal["supported", "conditional", "insufficient"]
    text: str
    evidence_ids: list[str] = Field(default_factory=list)


class Scenario(Contract):
    input_kg: float
    rate_percent: float
    output_kg: float
    period: str | None
    reported_basis: str
    assumption: str
    evidence_ids: list[str] = Field(min_length=1, max_length=4)


class ResponsePayload(Contract):
    user_language: Literal["es", "en", "pt"] = "es"
    status: Literal["answered", "partial", "abstained", "blocked", "unavailable"]
    answer: str
    cards: list[RouteAssessment] = Field(default_factory=list, max_length=3)
    claims: list[Claim] = Field(default_factory=list, max_length=36)
    options: list[AnswerOption] = Field(default_factory=list)
    mode: Literal["legacy", "synthesis", "grounded_rag", "verified_fallback", "evidence_only", "abstention"] = "legacy"
    elapsed_seconds: float | None = None
    limitations: list[str] = Field(default_factory=list)
    question_if_needed: str | None = None
    trace_id: str
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    aspects: list[AnswerAspect] = Field(default_factory=list)
    scenarios: list[Scenario] = Field(default_factory=list)
    materials: dict[Route, UserProfile] = Field(default_factory=dict)
    recommended_option: str | None = None
    retrieved_documents: int | None = None
    retrieved_fragments: int | None = None
