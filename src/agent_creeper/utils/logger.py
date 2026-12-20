import logging


def configure(level):
    logging.basicConfig(level=logging.WARNING)
    logging.getLogger("agent_creeper").setLevel(level)
    for name in (
        "LiteLLM",
        "LiteLLM Router",
        "LiteLLM Proxy",
        "httpx",
        "httpcore",
        "tavily",
    ):
        logging.getLogger(name).disabled = True
