import json
import logging

from anthropic import AsyncAnthropic
from openai import AsyncOpenAI

from app.config import settings

logger = logging.getLogger(__name__)


class LLMService:
    def __init__(self) -> None:
        self.claude = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
        self.openai = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    async def complete_json(self, prompt: str, max_tokens: int = 1500) -> dict:
        """Call Claude for JSON output. Falls back to OpenAI on error (or uses OpenAI directly if Claude not configured)."""
        if settings.anthropic_enabled:
            try:
                response = await self.claude.messages.create(
                    model=settings.ANTHROPIC_MODEL,
                    max_tokens=max_tokens,
                    messages=[{"role": "user", "content": prompt}],
                )
                text = response.content[0].text.strip()
                if text.startswith("```"):
                    text = text.split("```")[1]
                    if text.startswith("json"):
                        text = text[4:]
                return json.loads(text)
            except Exception as e:
                logger.warning("Claude failed (%s), falling back to OpenAI", e)

        return await self._openai_fallback(prompt, max_tokens)

    async def complete_text(self, prompt: str, max_tokens: int = 500) -> str:
        """Call Claude for plain text output. Falls back to OpenAI if Claude not configured."""
        if settings.anthropic_enabled:
            try:
                response = await self.claude.messages.create(
                    model=settings.ANTHROPIC_MODEL,
                    max_tokens=max_tokens,
                    messages=[{"role": "user", "content": prompt}],
                )
                return response.content[0].text.strip()
            except Exception as e:
                logger.warning("Claude text failed (%s), falling back to OpenAI", e)

        response = await self.openai.chat.completions.create(
            model=settings.OPENAI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""

    async def _openai_fallback(self, prompt: str, max_tokens: int) -> dict:
        response = await self.openai.chat.completions.create(
            model=settings.OPENAI_MODEL,
            response_format={"type": "json_object"},
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
        )
        return json.loads(response.choices[0].message.content or "{}")


_llm_service: LLMService | None = None


def get_llm_service() -> LLMService:
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service
