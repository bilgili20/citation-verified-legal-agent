"""One OpenAI-compatible chat client for both backends.

  local: Ollama  (base_url http://localhost:11434/v1)  -> development, demo
  api:   hosted  (e.g. OpenRouter)                     -> all reported experiment numbers

Structured output: when a JSON schema is given, the reply is parsed and validated for
required keys; on failure the model gets one retry with the error message.
Usage (calls, tokens, seconds) is added to state.usage when a state is passed.

Note for Ollama: its default context window is small. Start the server with a larger
context (e.g. OLLAMA_CONTEXT_LENGTH=16384 ollama serve) or long prompts get truncated.
"""
import json
import os
import time
from pathlib import Path

import httpx


def load_dotenv(path: str = ".env"):
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, base_url: str, model: str, api_key_env: str | None = None,
                 temperature: float = 0.7, top_p: float = 0.8, max_tokens: int = 1024,
                 timeout: float = 180.0, prompt_suffix: str = "", extra_body: dict | None = None):
        load_dotenv()
        self.base_url, self.model = base_url.rstrip("/"), model
        self.temperature, self.top_p, self.max_tokens = temperature, top_p, max_tokens
        self.prompt_suffix, self.extra_body = prompt_suffix, extra_body or {}
        headers = {"Content-Type": "application/json"}
        if api_key_env:
            key = os.environ.get(api_key_env)
            if not key:
                raise LLMError(f"Environment variable {api_key_env} is not set (put it in .env)")
            headers["Authorization"] = f"Bearer {key}"
        self.http = httpx.Client(headers=headers, timeout=timeout)

    @classmethod
    def from_config(cls, llm_cfg: dict):
        backend = llm_cfg[llm_cfg["backend"]]
        common = {k: llm_cfg[k] for k in ("temperature", "top_p", "max_tokens") if k in llm_cfg}
        return cls(**backend, **common)

    def chat(self, messages: list[dict], schema: dict | None = None, seed: int | None = None,
             state=None, max_tokens: int | None = None):
        msgs = [dict(m) for m in messages]
        if self.prompt_suffix and msgs and msgs[0]["role"] == "system":
            msgs[0]["content"] += self.prompt_suffix
        for attempt in range(2):
            body = {"model": self.model, "messages": msgs, "temperature": self.temperature,
                    "top_p": self.top_p, "max_tokens": max_tokens or self.max_tokens, **self.extra_body}
            if seed is not None:
                body["seed"] = seed
            if schema:
                body["response_format"] = {"type": "json_schema",
                                           "json_schema": {"name": "reply", "schema": schema, "strict": True}}
            t0 = time.time()
            for net_try in range(4):              # transient errors: 429 / 5xx / timeouts
                try:
                    r = self.http.post(f"{self.base_url}/chat/completions", json=body)
                except httpx.TransportError as e:
                    if net_try == 3:
                        raise LLMError(f"network: {e}")
                    time.sleep(2 ** net_try)
                    continue
                if r.status_code == 200 or (r.status_code not in (429, 500, 502, 503, 504)) or net_try == 3:
                    break
                time.sleep(2 ** net_try)
            if r.status_code != 200:
                raise LLMError(f"HTTP {r.status_code}: {r.text[:500]}")
            data = r.json()
            if "choices" not in data:
                raise LLMError(f"no choices in reply: {str(data)[:300]}")
            text = data["choices"][0]["message"].get("content") or ""
            if state is not None:
                u = data.get("usage", {})
                state.usage["llm_calls"] += 1
                state.usage["tokens_in"] += u.get("prompt_tokens", 0)
                state.usage["tokens_out"] += u.get("completion_tokens", 0)
                state.usage["cost_usd"] = state.usage.get("cost_usd", 0.0) + float(u.get("cost") or 0.0)
                state.usage["seconds"] += time.time() - t0
            if not schema:
                return text
            try:
                obj = json.loads(_strip_fences(text))
                missing = [k for k in schema.get("required", []) if k not in obj]
                if missing:
                    raise ValueError(f"missing keys {missing}")
                return obj
            except (json.JSONDecodeError, ValueError) as e:
                if attempt == 1:
                    raise LLMError(f"Invalid JSON after retry: {e}; reply was: {text[:300]}")
                msgs = msgs + [{"role": "assistant", "content": text},
                               {"role": "user", "content": f"Your reply was not valid JSON for the schema ({e}). "
                                                           "Reply again with only the JSON object."}]


def _strip_fences(text: str) -> str:
    t = text.strip()
    if "</think>" in t:                      # drop Qwen3 thinking block if present
        t = t.split("</think>", 1)[1].strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    return t.strip()
