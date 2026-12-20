import logging


def configure(level):
    app = logging.getLogger("agent_creeper")
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)-7s | %(message)s", datefmt="%H:%M:%S"
        )
    )
    app.handlers[:] = [handler]
    app.propagate = False
    app.setLevel(level)
    for name in (
        "LiteLLM",
        "LiteLLM Router",
        "LiteLLM Proxy",
        "httpx",
        "httpcore",
        "tavily",
    ):
        logging.getLogger(name).disabled = True
