"""Thin LLM client over plain HTTPS (no SDK dependency). Three providers, chosen with LLM_PROVIDER:

  rules      no LLM at all: recommendations, assistant and job-match feedback come from the rule-based engine
  ollama     a model running on your own machine through Ollama (nothing leaves your computer)
  anthropic  the Claude API (needs ANTHROPIC_API_KEY)

  gemini     Google Gemini API (needs GEMINI_API_KEY; model GEMINI_MODEL, default gemini-2.5-flash)

Each feature can use its own provider: LLM_PROVIDER_RECOMMENDATIONS, LLM_PROVIDER_ASSISTANT and LLM_PROVIDER_JOBMATCH
(for example Ollama for the assistant and Claude for Job Match). A feature without its own setting uses LLM_PROVIDER.

Left empty, the provider is "anthropic" when ANTHROPIC_API_KEY is set, otherwise "rules". Whatever the provider, a call that
fails (Ollama not running, model missing, timeout, invalid JSON) makes the caller fall back to the rule-based engine, so the
whole application keeps working offline.
"""
import json
import logging
import os
import time
import urllib.request
from typing import List, Optional

from .. import config  # noqa: F401 - loads backend/.env before the variables below are read

log = logging.getLogger("llm")
PROVIDERS = ("rules", "ollama", "anthropic", "gemini")
FEATURES = ("recommendations", "assistant", "jobmatch")


class LLMClient:
    def __init__(self, feature: str = ""):
        self.feature = feature
        self.api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        self.gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        self.gemini_model = (os.getenv("GEMINI_MODEL") or "gemini-2.5-flash").strip()
        self.gemini_url = (os.getenv("GEMINI_API_URL") or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        self.url = os.getenv("LLM_API_URL") or "https://api.anthropic.com/v1/messages"     # an empty line in .env means "use the default"
        self.ollama_url = (os.getenv("OLLAMA_URL") or "http://localhost:11434").rstrip("/")
        own = os.getenv(f"LLM_PROVIDER_{feature.upper()}", "").strip().lower() if feature else ""
        want = own if own in PROVIDERS else os.getenv("LLM_PROVIDER", "").strip().lower()
        self._want = want if want in PROVIDERS else ""
        self.model = (os.getenv("OLLAMA_MODEL") or "llama3.1") if self._want == "ollama" else \
            self.gemini_model if self._want == "gemini" else (os.getenv("LLM_MODEL") or "claude-sonnet-5-5")
        default = 180 if self._want == "ollama" else 40
        try:
            self.timeout = int((os.getenv("LLM_TIMEOUT") or "").strip() or default)
        except ValueError:
            self.timeout = default   # local models can be slow on a CPU
        try:
            self.num_ctx = int((os.getenv("OLLAMA_NUM_CTX") or "").strip() or 8192)   # Ollama's own default is small; job-match texts are long
        except ValueError:
            self.num_ctx = 8192
        self._ping = (0.0, None)
        self.last_error = ""

    @property
    def provider(self) -> str:
        if self._want in ("ollama", "rules"):
            return self._want
        if self._want == "gemini":
            return "gemini" if self.gemini_key else "rules"       # no key: behave as rules rather than fail on every call
        return "anthropic" if self.api_key else "rules"        # empty or "anthropic": Claude only when there is a key

    @property
    def available(self) -> bool:
        return self.provider in ("ollama", "anthropic", "gemini")

    def status(self) -> dict:
        """For the health check: provider, model and (for Ollama) whether the server answers and has the model. Cached for 20 s."""
        out = {"provider": self.provider, "model": self.model if self.available else None}
        if self._want == "gemini" and not self.gemini_key:
            out["problem"] = "LLM_PROVIDER=gemini but GEMINI_API_KEY is empty, so rules are used."
        if self.provider == "ollama":
            now = time.time()
            if now - self._ping[0] > 20:
                try:
                    with urllib.request.urlopen(f"{self.ollama_url}/api/tags", timeout=2) as r:
                        names = [m.get("name", "") for m in json.loads(r.read()).get("models", [])]
                    ok = any(n == self.model or (":" not in self.model and n.split(":")[0] == self.model) for n in names)
                    self._ping = (now, {"reachable": True, "model_installed": ok})
                except Exception as exc:  # noqa: BLE001
                    self._ping = (now, {"reachable": False, "model_installed": False, "error": str(exc)[:120]})
            out.update(self._ping[1])
        return out

    def complete(self, system: str, messages: List[dict], max_tokens: int = 900, temperature: float = 0.4,
                 json_mode: bool = False) -> Optional[str]:
        if not self.available:
            return None
        try:
            if self.provider == "ollama":
                return self._ollama(system, messages, max_tokens, temperature, json_mode)
            if self.provider == "gemini":
                return self._gemini(system, messages, max_tokens, temperature, json_mode)
            return self._anthropic(system, messages, max_tokens, temperature)
        except Exception as exc:  # noqa: BLE001 - any failure means "use the rules"
            detail = str(exc)
            if hasattr(exc, "read"):                      # an HTTP error: Google / Anthropic explain the reason in the body
                try:
                    detail += " - " + exc.read().decode("utf-8", "replace")[:300]
                except Exception:  # noqa: BLE001
                    pass
            self.last_error = detail[:400]
            log.warning("LLM call failed (%s): %s", self.provider, self.last_error)
            return None

    def _anthropic(self, system, messages, max_tokens, temperature) -> str:
        body = json.dumps({"model": self.model, "max_tokens": max_tokens, "temperature": temperature,
                           "system": system, "messages": messages}).encode()
        req = urllib.request.Request(self.url, data=body, method="POST", headers={
            "content-type": "application/json", "x-api-key": self.api_key, "anthropic-version": "2023-06-01"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read())
        return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()

    def _gemini(self, system, messages, max_tokens, temperature, json_mode) -> str:
        cfg = {"maxOutputTokens": max_tokens, "temperature": temperature}
        if "2.5" in self.gemini_model and "flash" in self.gemini_model:
            cfg["thinkingConfig"] = {"thinkingBudget": 0}     # otherwise "thinking" tokens eat the small answer budget and the reply comes back empty
        if json_mode:
            cfg["responseMimeType"] = "application/json"
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "model" if m.get("role") == "assistant" else "user", "parts": [{"text": m.get("content", "")}]} for m in messages],
                "generationConfig": cfg}
        req = urllib.request.Request(f"{self.gemini_url}/models/{self.gemini_model}:generateContent", data=json.dumps(body).encode(), method="POST",
                                     headers={"content-type": "application/json", "x-goog-api-key": self.gemini_key})   # key in a header, never in the URL/logs
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read())
        parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        return "".join(p.get("text", "") for p in parts).strip()

    def _ollama(self, system, messages, max_tokens, temperature, json_mode) -> str:
        body = {"model": self.model, "stream": False, "messages": [{"role": "system", "content": system}] + list(messages),
                "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": self.num_ctx}}
        if json_mode:
            body["format"] = "json"          # Ollama then returns valid JSON only
        req = urllib.request.Request(f"{self.ollama_url}/api/chat", data=json.dumps(body).encode(), method="POST",
                                     headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read())
        return (data.get("message", {}).get("content") or "").strip()


llm = LLMClient()
# one client per feature, so Recommendations, the assistant and Job Match can each use a different provider
feature_llm = {f: LLMClient(f) for f in FEATURES}


def overview() -> dict:
    """Admin view: which provider each feature uses right now (no keys are ever returned)."""
    return {"default": llm.status(), "features": {f: c.status() for f, c in feature_llm.items()}}
