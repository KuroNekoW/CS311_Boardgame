"""Generate grounded board-game rules answers from an assembled context."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Protocol

from ..config import (
    ANSWER_GENERATION_MAX_OUTPUT_TOKENS,
    ANSWER_GENERATION_TEMPERATURE,
    QUERY_REWRITE_MODEL,
)
from .models import GeneratedAnswer


_GENERATION_DIR = Path(__file__).resolve().parent
ANSWER_SCHEMA: dict[str, Any] = json.loads(
    (_GENERATION_DIR / "schemas" / "answer.schema.json").read_text(encoding="utf-8")
)
ANSWER_SYSTEM_PROMPT = (_GENERATION_DIR / "prompts" / "answer_system.txt").read_text(
    encoding="utf-8"
).strip()
ANSWER_SYSTEM_PROMPT_EN = (_GENERATION_DIR / "prompts" / "answer_system_en.txt").read_text(
    encoding="utf-8"
).strip()

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.S | re.I)
_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S | re.I)


def get_answer_system_prompt(language: str = "vi") -> str:
    """Return the system prompt whose few-shot exemplars match the target answer language."""
    if (language or "").strip().lower().startswith("en"):
        return ANSWER_SYSTEM_PROMPT_EN
    return ANSWER_SYSTEM_PROMPT


def _strip_reasoning_and_fence(raw_text: str) -> str:
    cleaned = _THINK_BLOCK_RE.sub("", raw_text or "").strip()
    m_fence = _FENCED_JSON_RE.search(cleaned)
    if m_fence:
        return m_fence.group(1).strip()
    return cleaned


class TextGenerationAdapter(Protocol):
    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_output_tokens: int,
        temperature: float,
    ) -> str: ...


def build_answer_prompt(
    question: str,
    context: dict[str, Any],
    language: str = "vi",
    *,
    conversation_history: list[dict[str, Any]] | None = None,
) -> str:
    if not question.strip():
        raise ValueError("question must contain non-whitespace text")
    context_text = context.get("context_text")
    if not isinstance(context_text, str) or not context_text.strip():
        raise ValueError("context_text must contain retrieved evidence")
    payload: dict[str, Any] = {
        "question": question.strip(),
        "answer_language": language,
        "context": context_text,
        "source_metadata": context.get("sources", []),
        "context_warnings": context.get("warnings", []),
    }
    if conversation_history:
        payload["conversation_history"] = [
            {"role": str(msg.get("role", "")), "content": str(msg.get("content", ""))}
            for msg in conversation_history
        ]
    return "Answer the question from this context.\n" + json.dumps(payload, ensure_ascii=False)


def generate_answer(
    question: str,
    context: dict[str, Any],
    adapter: TextGenerationAdapter,
    *,
    language: str = "vi",
    model: str = QUERY_REWRITE_MODEL,
    conversation_history: list[dict[str, Any]] | None = None,
) -> GeneratedAnswer:
    raw = adapter.generate(
        system_prompt=get_answer_system_prompt(language),
        user_prompt=build_answer_prompt(
            question,
            context,
            language,
            conversation_history=conversation_history,
        ),
        model=model,
        max_output_tokens=ANSWER_GENERATION_MAX_OUTPUT_TOKENS,
        temperature=ANSWER_GENERATION_TEMPERATURE,
        response_schema=ANSWER_SCHEMA,
    )
    cleaned_raw = _strip_reasoning_and_fence(raw)
    try:
        data = json.loads(cleaned_raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Answer generator returned invalid JSON") from exc
    if not isinstance(data, dict) or set(data) != set(ANSWER_SCHEMA["required"]):
        raise ValueError("Answer generator output does not match the answer schema")
    if data["status"] not in {"answered", "insufficient_evidence", "needs_clarification"}:
        raise ValueError("Answer generator returned an invalid status")
    if data["answer_basis"] not in {
        "direct_rule", "source_interpretation", "house_rule_suggestion", "insufficient_evidence"
    }:
        raise ValueError("Answer generator returned an invalid answer_basis")
    for field in ("answer", "clarification_question"):
        if data[field] is not None and not isinstance(data[field], str):
            raise ValueError(f"{field} must be a string or null")
    for field in ("claims", "citations", "caveats"):
        if not isinstance(data[field], list) or not all(isinstance(item, str) for item in data[field]):
            raise ValueError(f"{field} must be a list of strings")
    allowed_citations = {
        str(source.get("source_id")).strip().upper()
        for source in context.get("sources", [])
        if source.get("source_id")
    }
    normalized_citations: list[str] = []
    dropped_citations: list[str] = []
    for raw_citation in data["citations"]:
        cleaned = raw_citation.strip().strip("[]").strip().upper()
        if not cleaned:
            continue
        if cleaned not in allowed_citations:
            if cleaned not in dropped_citations:
                dropped_citations.append(cleaned)
            continue
        if cleaned not in normalized_citations:
            normalized_citations.append(cleaned)
    data["citations"] = normalized_citations
    if dropped_citations:
        note = (
            f"Removed invalid citation label(s) absent from context: {', '.join(dropped_citations)}."
            if language.lower().startswith("en")
            else f"Đã loại bỏ mã trích dẫn không có trong ngữ cảnh: {', '.join(dropped_citations)}."
        )
        data["caveats"] = [*data["caveats"], note]
    if not data["answer"].strip():
        if data["status"] == "needs_clarification" and data["clarification_question"]:
            data["answer"] = data["clarification_question"].strip()
        elif data["status"] == "insufficient_evidence":
            data["answer"] = (
                "Chưa đủ thông tin trong tài liệu tìm được để trả lời chắc chắn."
                if language.lower().startswith("vi")
                else "The retrieved sources do not contain enough information to answer reliably."
            )
        else:
            raise ValueError("Answer generator returned an empty answer for answered status")
    return GeneratedAnswer(**data, model_name=model)
