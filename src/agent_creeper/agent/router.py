def route(state, cfg, search):
    r = state["result"]
    if (
        state.get("stop")
        or not search.client
        or not r.missing_fields
        or r.metrics.search_queries >= cfg.max_search_requests
    ):
        return "finalize"
    return "search_planning"
