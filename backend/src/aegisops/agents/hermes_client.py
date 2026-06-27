"""Hermes Agent client wrapper and LLM abstraction.

Provides a unified interface for LLM calls, with support for:
- Direct LLM API calls (OpenAI-compatible)
- Hermes Agent integration (when available)
- Local model fallback
"""

import json
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from aegisops.config import get_settings
from aegisops import logger

_settings = get_settings()


class LLMClient:
    """Unified LLM client supporting multiple providers."""

    def __init__(self) -> None:
        self.provider = _settings.llm_provider
        self.api_key = _settings.llm_api_key
        self.model = _settings.llm_model
        self.base_url = _settings.llm_base_url or self._default_base_url()
        self.max_tokens = _settings.llm_max_tokens
        self.temperature = _settings.llm_temperature
        self._http_client: httpx.AsyncClient | None = None

    def _default_base_url(self) -> str:
        if self.provider == "deepseek":
            return "https://api.deepseek.com/v1"
        elif self.provider == "openai":
            return "https://api.openai.com/v1"
        elif self.provider == "qwen":
            return "https://dashscope.aliyuncs.com/compatible-mode/v1"
        return ""

    @property
    def client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(60.0, connect=10.0),
                headers={"Authorization": f"Bearer {self.api_key}"},
            )
        return self._http_client

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def chat(
        self,
        messages: list[dict[str, str]],
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Send a chat completion request to the LLM.

        Args:
            messages: List of message dicts with 'role' and 'content'
            temperature: Sampling temperature (overrides default)
            max_tokens: Max tokens to generate (overrides default)
            response_format: Optional response format constraint

        Returns:
            Parsed response dict
        """
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature or self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format

        try:
            response = await self.client.post("/chat/completions", json=payload)
            response.raise_for_status()
            data = response.json()

            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})

            logger.info(
                "llm_chat_completed",
                model=self.model,
                prompt_tokens=usage.get("prompt_tokens", 0),
                completion_tokens=usage.get("completion_tokens", 0),
            )

            return {
                "content": content,
                "usage": usage,
                "model": data.get("model", self.model),
            }
        except httpx.HTTPStatusError as e:
            logger.error(
                "llm_chat_failed",
                status_code=e.response.status_code,
                error=str(e),
            )
            raise

    async def chat_structured(
        self,
        messages: list[dict[str, str]],
        output_schema: dict[str, Any],
    ) -> dict[str, Any]:
        """Chat with structured JSON output.

        Uses JSON mode or schema injection to ensure valid output.
        """
        # Inject schema into system message
        schema_prompt = f"""
You must respond with a valid JSON object matching this schema:
```json
{json.dumps(output_schema, indent=2, ensure_ascii=False)}
```
Do not include any text outside the JSON object.
"""
        messages_with_schema = [
            {"role": "system", "content": schema_prompt},
            *messages,
        ]

        result = await self.chat(
            messages_with_schema,
            response_format={"type": "json_object"},
        )

        try:
            return json.loads(result["content"])
        except json.JSONDecodeError as e:
            logger.error("llm_json_parse_failed", content=result["content"], error=str(e))
            raise ValueError(f"LLM returned invalid JSON: {e}")

    async def close(self) -> None:
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()


class HermesSkillClient:
    """Client for invoking Hermes Agent skills.

    Wraps Hermes Agent's skill execution API for seamless integration.
    When Hermes is not available, falls back to direct LLM calls.
    """

    def __init__(self, skill_registry_url: str | None = None) -> None:
        self.skill_registry_url = skill_registry_url or ""
        self._llm = LLMClient()
        self._use_hermes = bool(self.skill_registry_url)

    async def invoke_skill(
        self,
        skill_name: str,
        inputs: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Invoke a Hermes skill or fallback to LLM.

        Args:
            skill_name: Name of the skill to invoke
            inputs: Skill input parameters
            context: Optional context for the skill execution

        Returns:
            Skill execution result
        """
        if self._use_hermes:
            # TODO: Implement actual Hermes skill invocation
            # This would call the Hermes Agent API to execute the skill
            pass

        # Fallback: use LLM with skill-specific prompt
        return await self._fallback_to_llm(skill_name, inputs, context)

    async def _fallback_to_llm(
        self,
        skill_name: str,
        inputs: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Fallback to direct LLM call when Hermes is unavailable."""
        prompt = self._build_skill_prompt(skill_name, inputs, context)
        result = await self._llm.chat(
            messages=[
                {"role": "system", "content": "You are an expert operations AI agent."},
                {"role": "user", "content": prompt},
            ]
        )
        return {
            "skill": skill_name,
            "output": result["content"],
            "source": "llm_fallback",
        }

    def _build_skill_prompt(
        self,
        skill_name: str,
        inputs: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> str:
        """Build a prompt that simulates a skill invocation."""
        prompt = f"Execute skill: {skill_name}\n\nInputs:\n"
        for key, value in inputs.items():
            prompt += f"- {key}: {value}\n"
        if context:
            prompt += f"\nContext:\n{json.dumps(context, ensure_ascii=False, indent=2)}\n"
        return prompt

    async def close(self) -> None:
        await self._llm.close()
