from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Score = Annotated[float, Field(ge=0, le=1)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, validate_assignment=True)


class Evidence(Schema):
    url: str
    title: str = ""
    text: str
    emails: list[str] = []
    profiles: dict[str, str] = {}
    status: int | None = None
    tokens: int = 0


class Claim(Schema):
    source_url: Text
    quote: Text


class Fact(Claim):
    value: Text
    inferred: bool


class Person(Claim):
    name: Text
    role: Text


class Extraction(Schema):
    conflicting_profiles: list[str] = []
    company_name: Fact | None
    company_headquarters: Fact | None = None
    company_overview: Fact | None
    target_audience: list[Fact]
    leadership: list[Person]


class Audience(Schema):
    audience: Text
    evidence_type: Literal["explicit", "inferred"]


class Contact(Schema):
    email: Text
    purpose: Text
    source_url: Text


class Verification(Schema):
    status: Literal["verified", "ambiguous", "unverified", "not_found"] = "not_found"
    identity_match_score: Score | None = None
    source_urls: list[str] = []


class Member(Schema):
    name: Text
    role: Text
    linkedin_url: str | None = None
    source_url: Text
    quote: str = Field(default="", exclude=True, repr=False)
    linkedin_verification: Verification = Verification()


class Error(Schema):
    stage: str
    error_type: str
    message: str
    url: str | None = None


class Metrics(Schema):
    pages_attempted: int = 0
    pages_crawled: int = 0
    search_queries: int = 0
    llm_calls: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    execution_time_seconds: float = 0
    raw_html_bytes: int = 0
    cleaned_text_bytes: int = 0
    estimated_context_reduction: Score | None = None
    models_used: list[str] = []


class CompanySources(Schema):
    company_name: Text | None = None
    company_headquarters: Text | None = None
    company_overview: Text | None = None
    target_audience: dict[Text, Text] = {}


class Company(Schema):
    company_name: str | None = None
    company_headquarters: Text | None = None
    company_overview: str | None = None
    target_audience: list[Audience] = []
    source_urls: CompanySources = CompanySources()
    trace: list[dict] = Field(default_factory=list, exclude=True, repr=False)
    domain: str
    status: Literal["failed", "partial", "success"] = "failed"
    contact_points: list[Contact] = []
    leadership: list[Member] = []
    data_confidence_score: Score = 0
    sources: list[str] = []
    missing_fields: list[str] = []
    metrics: Metrics = Metrics()
    errors: list[Error] = []

    def error(self, stage, exc, url=None):
        self.errors.append(
            Error(
                stage=stage,
                error_type=type(exc).__name__,
                message=f"{stage} failed ({type(exc).__name__})",
                url=url,
            )
        )


class Metadata(Schema):
    total_domains: int
    successful: int
    partial: int
    failed: int
    llm_provider: str
    llm_model: str
    total_execution_time_seconds: float
    illustrative: bool = False


class Batch(Schema):
    metadata: Metadata
    companies: list[Company]
