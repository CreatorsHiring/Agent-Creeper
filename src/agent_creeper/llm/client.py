import asyncio
import os

from ..utils.metrics import usage

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")


class LLMService:
    def __init__(self, cfg, result):
        self.cfg = cfg
        self.conflicts = set()
        self.result = result
        self.metrics = result.metrics

    @property
    def available(self):
        return self.metrics.llm_calls < self.cfg.max_llm_calls and (
            not self.cfg.llm_model.startswith("gemini/")
            or bool(self.cfg.gemini_api_key.get_secret_value())
            or bool(self.cfg.fallback_model)
        )

    async def generate(self, system: str, user: str, schema=None):
        if not self.available:
            raise RuntimeError("No credentials or call budget")
        import litellm

        litellm.suppress_debug_info = True
        timeout = self.cfg.request_timeout_ms / 1000
        for model in filter(None, [self.cfg.llm_model, self.cfg.fallback_model]):
            options = {}
            if model.startswith("gemini/"):
                if not self.cfg.gemini_api_key.get_secret_value():
                    continue
                options["api_key"] = self.cfg.gemini_api_key.get_secret_value()
            if schema:
                if not litellm.supports_response_schema(model=model):
                    self.result.error("unsupported_schema", ValueError())
                    continue
                options["response_format"] = schema
            for attempt in range(2):
                if not self.available:
                    break
                self.metrics.llm_calls += 1
                if model not in self.metrics.models_used:
                    self.metrics.models_used.append(model)
                try:
                    async with asyncio.timeout(timeout):
                        r = await litellm.acompletion(
                            model=model,
                            messages=[
                                {"role": "system", "content": system},
                                {"role": "user", "content": user},
                            ],
                            timeout=timeout,
                            num_retries=0,
                            **options,
                        )
                    usage(self.metrics, r, litellm)
                    content = r.choices[0].message.content
                    return schema.model_validate_json(content) if schema else content
                except Exception as exc:
                    self.result.error("llm", exc)
                    if not isinstance(
                        exc, (TimeoutError, litellm.Timeout, litellm.APIConnectionError)
                    ) and getattr(exc, "status_code", 0) not in (
                        429,
                        500,
                        502,
                        503,
                        504,
                    ):
                        break
                    if not attempt and self.available:
                        delay = getattr(
                            getattr(exc, "response", None), "headers", {}
                        ).get("retry-after", "1")
                        if not str(delay).isdigit():
                            break
                        await asyncio.sleep(int(delay))
        raise RuntimeError("Generation unavailable")
