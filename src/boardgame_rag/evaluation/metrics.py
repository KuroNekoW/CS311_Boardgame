"""Core evaluation metrics and LLM-as-a-Judge helpers for BoardGame Rules RAG."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Callable

import requests

VALID_VERDICTS = {"YES", "NO", "CONDITIONAL", "NOT_FOUND"}

VERDICT_SYNONYMS = {
    "YES": "YES",
    "ALLOWED": "YES",
    "LEGAL": "YES",
    "VALID": "YES",
    "TRUE": "YES",
    "NO": "NO",
    "NOT_ALLOWED": "NO",
    "ILLEGAL": "NO",
    "INVALID": "NO",
    "FALSE": "NO",
    "CONDITIONAL": "CONDITIONAL",
    "DEPENDS": "CONDITIONAL",
    "IT_DEPENDS": "CONDITIONAL",
    "NOT_FOUND": "NOT_FOUND",
    "UNKNOWN": "NOT_FOUND",
    "INSUFFICIENT": "NOT_FOUND",
}

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S | re.I)
_JSON_OBJ_RE = re.compile(r"\{.*\}", re.S)
_WORD_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "to", "of",
    "in", "on", "at", "for", "and", "or", "if", "it", "this", "that", "you",
    "your", "can", "may", "do", "does", "with", "as", "by", "from",
}


def normalize_verdict(verdict: str | None) -> str | None:
    """Normalize a verdict label into YES / NO / CONDITIONAL / NOT_FOUND."""
    if verdict is None:
        return None
    key = re.sub(r"[\s-]+", "_", str(verdict).strip().upper())
    if not key or key in {"NONE", "NULL", "N/A"}:
        return None
    return VERDICT_SYNONYMS.get(key, key)


def compute_verdict_match(pred_verdict: str | None, expected_verdict: str | None) -> float | None:
    """Exact-match score (1.0 / 0.0) for yes_no_verdict items; None if expected_verdict is None."""
    norm_exp = normalize_verdict(expected_verdict)
    if norm_exp is None:
        return None
    norm_pred = normalize_verdict(pred_verdict)
    return 1.0 if norm_pred == norm_exp else 0.0


def load_manifest_game_map(manifest_path: Path | None) -> dict[str, str]:
    """Load {doc_id: game_id} mapping from processed manifest.jsonl."""
    if not manifest_path or not manifest_path.exists():
        return {}
    mapping: dict[str, str] = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        doc_id = row.get("doc_id")
        game_id = row.get("game_id")
        if doc_id and game_id:
            mapping[doc_id] = game_id
    return mapping


def compute_game_context_match(
    retrieved_doc_ids: list[str] | None,
    expected_game_id: str,
    manifest_game_map: dict[str, str] | None = None,
) -> float | None:
    """Return 1.0 if all retrieved docs belong to expected_game_id, 0.0 if any mismatch, None if empty."""
    if not retrieved_doc_ids:
        return None
    game_map = manifest_game_map or {}
    for doc_id in retrieved_doc_ids:
        doc_game = game_map.get(doc_id)
        if not doc_game:
            doc_game = doc_id.split("__", 1)[0] if "__" in doc_id else ""
        if doc_game != expected_game_id:
            return 0.0
    return 1.0


def build_correctness_judge_prompt(
    question: str,
    ground_truth_answer: str,
    predicted_answer: str,
    game_name: str,
) -> str:
    """Build fixed-rubric prompt to evaluate Answer Correctness (0.0 / 0.5 / 1.0)."""
    return (
        f"You are an impartial board game rules evaluator for the game '{game_name}'.\n"
        "Compare the Chatbot Answer strictly against the Verified Reference Answer.\n\n"
        "Scoring rubric for score (must be 0.0, 0.5, or 1.0):\n"
        "- 1.0: Accurately matches the core ruling/conclusion and key rule conditions of the Verified Reference Answer.\n"
        "- 0.5: Partially correct — gives the right core YES/NO verdict or main rule conclusion (including an accurate base-game ruling), "
        "even if a secondary exception, edition caveat, or supporting detail is missing or slightly imprecise. "
        "Do NOT collapse partially correct answers down to 0.0.\n"
        "- 0.0: Wrong ruling, directly contradicts the reference conclusion, OR refuses/abstains "
        "(for example saying 'not enough information', 'sources do not specify', or 'cannot verify') "
        "when the Verified Reference Answer gives a concrete ruling.\n\n"
        f"Question:\n{question}\n\n"
        f"Verified Reference Answer:\n{ground_truth_answer}\n\n"
        f"Chatbot Answer:\n{predicted_answer}\n\n"
        'Return ONLY valid JSON: {"score": 0.0 | 0.5 | 1.0, "reason": "<1-2 concise sentences>"}'
    )


def build_faithfulness_judge_prompt(
    question: str,
    contexts: list[str],
    predicted_answer: str,
) -> str:
    """Build fixed-rubric prompt to evaluate Faithfulness to retrieved RAG contexts (0.0 to 1.0)."""
    joined_ctx = "\n\n---\n\n".join(contexts[:6])
    return (
        "You are an impartial RAG faithfulness evaluator.\n"
        "Check whether the claims in Chatbot Answer are supported by Retrieved Contexts without inventing rules.\n\n"
        "Scoring rubric for score (float between 0.0 and 1.0):\n"
        "- 1.0: Every factual rule claim in Chatbot Answer is grounded in Retrieved Contexts (or clearly states not enough info).\n"
        "- 0.5: Mixed; some claims are grounded, others extrapolate or lack support in Contexts.\n"
        "- 0.0: Contradicts Retrieved Contexts or fabricates rules not present in Contexts.\n\n"
        f"Question:\n{question}\n\n"
        f"Retrieved Contexts:\n{joined_ctx}\n\n"
        f"Chatbot Answer:\n{predicted_answer}\n\n"
        'Return ONLY valid JSON: {"score": <float 0.0..1.0>, "reason": "<1-2 concise sentences>"}'
    )


def parse_judge_json(raw_text: str, snap_to_half: bool = False) -> dict:
    """Parse LLM judge JSON safely from plain text or fenced markdown blocks."""
    text = (raw_text or "").strip()
    candidate = None

    m_fence = _JSON_BLOCK_RE.search(text)
    if m_fence:
        candidate = m_fence.group(1)
    else:
        m_obj = _JSON_OBJ_RE.search(text)
        if m_obj:
            candidate = m_obj.group(0)

    if not candidate:
        return {
            "score": None,
            "reason": "Judge JSON parse error: no JSON object found",
            "parse_error": True,
            "raw": text[:300],
        }

    try:
        data = json.loads(candidate)
        raw_score = data.get("score")
        if raw_score is None or isinstance(raw_score, bool):
            raise ValueError("Missing numeric score")
        score = max(0.0, min(1.0, float(raw_score)))
        if snap_to_half:
            score = round(score * 2.0) / 2.0
        reason = str(data.get("reason", "")).strip() or "No reason provided."
        return {"score": score, "reason": reason, "parse_error": False}
    except (json.JSONDecodeError, ValueError, TypeError) as exc:
        return {
            "score": None,
            "reason": f"Judge JSON parse error: {exc}",
            "parse_error": True,
            "raw": text[:300],
        }


def _content_tokens(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall((text or "").lower()) if w not in _STOPWORDS}


def mock_judge_fn(payload: dict) -> dict:
    """Deterministic offline overlap judge for pipeline sanity checks without LLM API costs."""
    pred = (payload.get("predicted_answer") or "").strip()
    ref = (payload.get("ground_truth_answer") or "").strip()
    contexts = payload.get("contexts") or []

    if not pred:
        corr_score = 0.0
        corr_reason = "Mock judge: empty predicted answer."
    else:
        pred_toks = _content_tokens(pred)
        ref_toks = _content_tokens(ref)
        if not pred_toks or not ref_toks:
            corr_score = 0.0
            corr_reason = "Mock judge: insufficient content tokens."
        else:
            recall = len(pred_toks & ref_toks) / len(ref_toks)
            precision = len(pred_toks & ref_toks) / len(pred_toks)
            f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
            if f1 >= 0.70 or recall >= 0.80:
                corr_score = 1.0
            elif f1 >= 0.30 or recall >= 0.35:
                corr_score = 0.5
            else:
                corr_score = 0.0
            corr_reason = f"Mock overlap judge (token F1={f1:.2f}, recall={recall:.2f})."

    if not contexts:
        faith_score = None
        faith_reason = None
    elif not pred:
        faith_score = 0.0
        faith_reason = "Mock judge: empty predicted answer."
    else:
        pred_toks = _content_tokens(pred)
        ctx_toks = _content_tokens("\n".join(contexts))
        if not pred_toks or not ctx_toks:
            faith_score = 0.0
        else:
            faith_score = round(min(1.0, len(pred_toks & ctx_toks) / len(pred_toks)), 4)
        faith_reason = f"Mock context grounding overlap={faith_score:.2f}."

    return {
        "answer_correctness": corr_score,
        "correctness_reason": corr_reason,
        "faithfulness": faith_score,
        "faithfulness_reason": faith_reason,
    }


def _evaluate_with_llm_caller(payload: dict, llm_call: Callable[[str], str]) -> dict:
    """Run Correctness + optional Faithfulness LLM-as-a-Judge using a shared caller."""
    corr_prompt = build_correctness_judge_prompt(
        question=payload["question"],
        ground_truth_answer=payload["ground_truth_answer"],
        predicted_answer=payload.get("predicted_answer", ""),
        game_name=payload.get("game_name", payload.get("game_id", "")),
    )
    corr_parsed = parse_judge_json(llm_call(corr_prompt), snap_to_half=True)

    contexts = payload.get("contexts") or []
    if contexts:
        faith_prompt = build_faithfulness_judge_prompt(
            question=payload["question"],
            contexts=contexts,
            predicted_answer=payload.get("predicted_answer", ""),
        )
        faith_parsed = parse_judge_json(llm_call(faith_prompt), snap_to_half=False)
        faith_score = faith_parsed["score"]
        faith_reason = faith_parsed["reason"]
    else:
        faith_score = None
        faith_reason = None

    return {
        "answer_correctness": corr_parsed["score"],
        "correctness_reason": corr_parsed["reason"],
        "faithfulness": faith_score,
        "faithfulness_reason": faith_reason,
    }


def make_openai_compatible_judge(
    model: str | None = None,
    api_key: str | None = None,
    base_url: str | None = None,
) -> Callable[[dict], dict]:
    """Create an LLM-as-a-Judge callable for OpenAI-compatible chat completions APIs."""
    resolved_key = api_key or os.environ.get("OPENAI_API_KEY", "")
    if not resolved_key:
        raise ValueError("OPENAI_API_KEY environment variable is required for openai judge.")
    resolved_base = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    resolved_model = model or os.environ.get("LLM_JUDGE_MODEL") or "gpt-4o-mini"

    def _call(prompt: str) -> str:
        resp = requests.post(
            f"{resolved_base}/chat/completions",
            headers={
                "Authorization": f"Bearer {resolved_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": resolved_model,
                "temperature": 0.0,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]

    return lambda payload: _evaluate_with_llm_caller(payload, _call)


def make_gemini_judge(
    model: str | None = None,
    api_key: str | None = None,
) -> Callable[[dict], dict]:
    """Create an LLM-as-a-Judge callable using the Gemini REST API."""
    resolved_key = api_key or os.environ.get("GEMINI_API_KEY", "")
    if not resolved_key:
        raise ValueError("GEMINI_API_KEY environment variable is required for gemini judge.")
    resolved_model = model or os.environ.get("LLM_JUDGE_MODEL") or "gemini-2.5-flash"

    def _call(prompt: str) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{resolved_model}:generateContent"
        resp = requests.post(
            url,
            params={"key": resolved_key},
            headers={"Content-Type": "application/json"},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.0},
            },
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]

    return lambda payload: _evaluate_with_llm_caller(payload, _call)
