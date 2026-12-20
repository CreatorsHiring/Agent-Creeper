from typing import TypedDict

from ..schemas import Company, Evidence


class AgentState(TypedDict, total=False):
    result: Company
    discovered: dict[str, tuple[int, int]]
    visited: set[str]
    failed: set[str]
    pages: list[tuple[str, str, int]]
    evidence: list[Evidence]
    external: list[Evidence]
    queries: list[str]
    query: str
    unresolved: list[str]
    stop: bool
