import os
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field, NonNegativeInt, PositiveInt, SecretStr


class Config(BaseModel):
    llm_model: str = Field("gemini/gemini-3.1-flash-lite", pattern=r"^\S+/\S+$")
    fallback_model: str = ""
    gemini_api_key: SecretStr = SecretStr("")
    tavily_api_key: SecretStr = SecretStr("")
    max_pages_per_domain: PositiveInt = 8
    max_crawl_depth: NonNegativeInt = 2
    max_search_requests: NonNegativeInt = 10
    save_research_trace: bool = False
    identity_margin: float = Field(0.08, gt=0, le=1)
    max_llm_calls: NonNegativeInt = 8
    max_context_tokens: PositiveInt = 12000
    max_tokens_per_page: PositiveInt = 2500
    request_timeout_ms: PositiveInt = 30000
    domain_timeout_seconds: PositiveInt = 180
    max_concurrent_domains: PositiveInt = 2
    headless: bool = True
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    output_file: str | None = Field(None, min_length=1)
    identity_threshold: float = Field(0.85, ge=0.85, le=1)

    @classmethod
    def load(cls, **options):
        load_dotenv()
        return cls(
            **{
                key: options.get(key)
                if options.get(key) is not None
                else os.environ.get(key.upper(), field.default)
                for key, field in cls.model_fields.items()
            }
        )
