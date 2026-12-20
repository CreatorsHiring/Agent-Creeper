from langgraph.graph import END, START, StateGraph

from .nodes import Nodes
from .router import route
from .state import AgentState


def workflow(cfg, fetch, llm, search):
    n = Nodes(cfg, fetch, llm, search)
    g = StateGraph(AgentState)
    for name in (
        "crawl",
        "preprocess",
        "extract",
        "entity_resolution",
        "validate",
        "search_planning",
        "search",
        "finalize",
    ):
        g.add_node(name, getattr(n, name + "_node"))
    for a, b in [
        (START, "crawl"),
        ("crawl", "preprocess"),
        ("preprocess", "extract"),
        ("extract", "entity_resolution"),
        ("entity_resolution", "validate"),
        ("finalize", END),
    ]:
        g.add_edge(a, b)
    g.add_conditional_edges("validate", lambda s: route(s, cfg, search))
    g.add_conditional_edges(
        "search_planning", lambda s: "search" if s["query"] else "finalize"
    )
    g.add_conditional_edges("search", lambda s: "finalize" if s["stop"] else "extract")
    return g.compile()
