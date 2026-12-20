import re


def needs_roster(state):
    if any(q.startswith("Who are the founders") for q in state.get("queries", [])):
        return False
    founders = [p for p in state["result"].leadership if "founder" in p.role.lower()]
    if not founders:
        return True
    if len(founders) == 1 and re.search(r"co[- ]?founder", founders[0].role, re.I):
        return True
    counts = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
    return any(
        counts.get(n, int(n) if n.isdigit() else 0) > len(founders)
        for d in state.get("evidence", [])
        for n in re.findall(
            r"\b(two|three|four|five|six|\d{1,2}) (?:co[- ]?)?founders\b",
            d.text.lower(),
        )
    )


def route(state, cfg, search):
    r = state["result"]
    # One base pass plus bounded follow-ups proportional to gaps and team size.
    gaps = len(set(r.missing_fields) - {"leadership.linkedin_url"})
    allowance = min(cfg.max_search_requests, 3 + gaps + 3 * len(r.leadership))
    if (
        state.get("stop")
        or not search.client
        or (
            not r.missing_fields
            and not (
                needs_roster(state)
                and any("founder" in p.role.lower() for p in r.leadership)
            )
        )
        or r.metrics.search_queries >= allowance
    ):
        return "finalize"
    return "search_planning"
