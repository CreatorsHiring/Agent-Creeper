def usage(metrics, response, lib):
    u = getattr(response, "usage", None)
    if u is None:
        return
    for key, field in [
        ("input_tokens", "prompt_tokens"),
        ("output_tokens", "completion_tokens"),
    ]:
        n = getattr(u, field, None)
        if n is not None:
            setattr(metrics, key, (getattr(metrics, key) or 0) + n)
    try:
        price = lib.completion_cost(completion_response=response)
    except Exception:
        price = None
    if price is not None:
        metrics.estimated_cost_usd = (metrics.estimated_cost_usd or 0) + price
