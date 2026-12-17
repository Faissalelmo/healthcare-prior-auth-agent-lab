"""A chat model with tool calling behind any OpenAI-compatible endpoint.

Every answer is cached on disk, keyed by the model and the full conversation
so far (messages and tool definitions). A run stopped by a rate limit picks up
where it stopped, re-scoring costs nothing, and the token counts and latency
recorded with the first answer are reported again on a cache hit, so a re-run
does not make a model look free and instant.

Configured by environment variables, one prefix per model role:

    AGENT_BASE_URL  AGENT_API_KEY  AGENT_MODEL  [AGENT_PAUSE]  [AGENT_MAX_TOKENS]
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "data" / "cache"


class LLMError(RuntimeError):
    pass


@dataclass
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0

    def add(self, other: dict) -> None:
        self.calls += 1
        self.prompt_tokens += other.get("prompt_tokens", 0)
        self.completion_tokens += other.get("completion_tokens", 0)
        self.seconds += other.get("seconds", 0.0)


@dataclass
class ChatModel:
    base_url: str
    api_key: str
    model: str
    pause: float = 0.0
    max_tokens: int = 4000
    live_calls: int = 0
    usage: Usage = field(default_factory=Usage)

    @classmethod
    def from_env(cls, role: str) -> ChatModel:
        prefix = role.upper()
        try:
            return cls(
                base_url=os.environ[f"{prefix}_BASE_URL"].rstrip("/"),
                api_key=os.environ.get(f"{prefix}_API_KEY", "none"),
                model=os.environ[f"{prefix}_MODEL"],
                pause=float(os.environ.get(f"{prefix}_PAUSE", "0")),
                max_tokens=int(os.environ.get(f"{prefix}_MAX_TOKENS", "4000")),
            )
        except KeyError as missing:
            raise LLMError(f"{missing.args[0]} is not set - see .env.example") from None

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """The assistant message for this conversation, exactly as the endpoint returned it.

        The message is kept whole (including provider fields such as Gemini's
        thought signatures), because it has to be sent back unchanged on the
        next turn of a tool loop.
        """
        key = hashlib.sha256(
            json.dumps([self.model, messages, tools or []], sort_keys=True).encode()
        ).hexdigest()[:32]
        path = CACHE_DIR / f"{key}.json"
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.usage.add(saved["usage"])
            return saved["message"]
        message, usage = self._call(messages, tools)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"model": self.model, "message": message, "usage": usage}), encoding="utf-8")
        self.usage.add(usage)
        return message

    def _call(self, messages: list[dict], tools: list[dict] | None) -> tuple[dict, dict]:
        body: dict = {"model": self.model, "messages": messages, "temperature": 0, "max_tokens": self.max_tokens}
        if tools:
            body["tools"] = tools
        headers = {"Authorization": f"Bearer {self.api_key}"}
        last = ""
        for attempt in range(8):
            if self.pause:
                time.sleep(self.pause)
            started = time.perf_counter()
            try:
                response = httpx.post(f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=240)
            except httpx.HTTPError as exc:
                last = f"{type(exc).__name__}: {exc}"
                time.sleep(5 * (attempt + 1))
                continue
            seconds = time.perf_counter() - started
            if response.status_code == 200:
                data = response.json()
                choice = data["choices"][0]
                message = choice["message"]
                if choice.get("finish_reason") == "length":
                    last = "the answer was cut off at the token limit"
                    continue
                if not (message.get("content") or "").strip() and not message.get("tool_calls"):
                    last = "empty answer"
                    continue
                self.live_calls += 1
                u = data.get("usage") or {}
                usage = {"prompt_tokens": u.get("prompt_tokens", 0),
                         "completion_tokens": u.get("completion_tokens", 0), "seconds": round(seconds, 3)}
                return _clean(message), usage
            last = f"HTTP {response.status_code}: {response.text[:300]}"
            if response.status_code in (429, 500, 502, 503, 504):
                time.sleep(_retry_after(response) or min(90, 10 * (attempt + 1)))
                continue
            break
        raise LLMError(f"{self.model} did not answer - {last}")


def _clean(message: dict) -> dict:
    """Keep what must be echoed back; drop provider-only fields that some endpoints reject."""
    keep = {"role": "assistant", "content": message.get("content") or ""}
    if message.get("tool_calls"):
        keep["tool_calls"] = message["tool_calls"]
    return keep


def _retry_after(response: httpx.Response) -> float | None:
    header = response.headers.get("retry-after")
    if header:
        try:
            return min(120.0, float(header) + 1)
        except ValueError:
            pass
    match = re.search(r"try again in ([\d.]+)s", response.text)
    return min(120.0, float(match.group(1)) + 1) if match else None


def parse_json(text: str) -> dict:
    """The JSON object in a model's answer, whether or not it wrapped it in a fence."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip())
    try:
        value = json.loads(cleaned)
    except ValueError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise LLMError(f"not JSON: {text[:120]!r}") from None
        try:
            value = json.loads(cleaned[start : end + 1])
        except ValueError:
            raise LLMError(f"not JSON: {text[:120]!r}") from None
    if not isinstance(value, dict):
        raise LLMError("the answer is JSON but not an object")
    return value


def load_env(path: Path | None = None) -> None:
    """Read KEY=value lines from `.env` into the environment (no dependency needed)."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, _, value = line.partition("=")
            os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))
