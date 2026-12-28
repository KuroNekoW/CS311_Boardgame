"""Adapter bridging boardgame_rag Retriever -> ContextAssembler -> Generator to evaluate_chatbot."""

from __future__ import annotations

from typing import Any, Callable

from ..config import QUERY_REWRITE_MODEL
from .crawl_forum_qa import infer_expected_verdict
from .metrics import _evaluate_with_llm_caller


def _safe_classify(question: str) -> Any:
    """Classify query safely even if games_metadata.jsonl is absent during offline tests."""
    from ..query import classify_query

    try:
        return classify_query(question)
    except FileNotFoundError:
        return classify_query(question, catalog=[])


def make_rag_chatbot_fn(
    *,
    limit: int = 7,
    dense_only: bool = False,
    rerank: bool = True,
    language: str = "en",
    use_rewrite: bool = False,
    base_game_only: bool = False,
    use_game_filter: bool = True,
    use_adaptive: bool = False,
    retriever: Any = None,
    assembler: Any = None,
    answer_adapter: Any = None,
    query_adapter: Any = None,
) -> Callable[[str, str], dict]:
    """Build a stateful chatbot_fn reusing single Retriever, ContextAssembler, and LLM adapter."""
    state: dict[str, Any] = {
        "retriever": retriever,
        "assembler": assembler,
        "answer_adapter": answer_adapter,
        "query_adapter": query_adapter or answer_adapter,
    }

    def _ensure_components() -> None:
        if state["retriever"] is None:
            from ..retrieval import Retriever

            state["retriever"] = Retriever()
        if state["assembler"] is None:
            from ..context import ContextAssembler

            state["assembler"] = ContextAssembler()
        if state["answer_adapter"] is None:
            from ..generation import LocalAnswerAdapter

            shared_llm = LocalAnswerAdapter()
            state["answer_adapter"] = shared_llm
            if state["query_adapter"] is None:
                state["query_adapter"] = shared_llm
        elif state["query_adapter"] is None:
            state["query_adapter"] = state["answer_adapter"]

    def _chatbot(question: str, game_id: str) -> dict:
        from ..generation import generate_answer

        _ensure_components()
        classification = _safe_classify(question)
        edition_id = getattr(classification, "edition_hint", None)
        expansion_id = getattr(classification, "expansion_hint", None)
        active_game_id = (game_id or getattr(classification, "game_id", None)) if use_game_filter else None

        search_query = question
        answer_question = question
        keyword_query = None
        if use_rewrite:
            from ..query import normalize_and_translate_query

            rewrite = normalize_and_translate_query(
                question,
                state["query_adapter"],
                classification,
            )
            search_query = rewrite.translated_query
            answer_question = rewrite.normalized_query
            keyword_query = " ".join(rewrite.preserved_terms) if rewrite.preserved_terms else None

        relaxed_filters = False
        if use_adaptive and not dense_only:
            from ..retrieval import adaptive_retrieve

            hits, adaptive_meta = adaptive_retrieve(
                state["retriever"],
                search_query,
                limit=limit,
                game_id=active_game_id,
                edition_id=edition_id,
                expansion_id=expansion_id,
                keyword_query=keyword_query or "",
                rerank=rerank,
                base_game_only=base_game_only,
            )
            relaxed_filters = bool(adaptive_meta.get("relaxed_filters"))
        else:
            hits = state["retriever"].retrieve(
                search_query,
                limit=limit,
                game_id=active_game_id,
                edition_id=edition_id,
                expansion_id=expansion_id,
                keyword_query=keyword_query,
                dense_only=dense_only,
                rerank=rerank,
                base_game_only=base_game_only,
            )
            if not hits and (edition_id or expansion_id or base_game_only):
                relaxed_filters = True
                hits = state["retriever"].retrieve(
                    search_query,
                    limit=limit,
                    game_id=active_game_id,
                    edition_id=None,
                    expansion_id=None,
                    keyword_query=keyword_query,
                    dense_only=dense_only,
                    rerank=rerank,
                    base_game_only=False,
                )

        if not hits:
            return {
                "answer": "The retrieved sources do not contain enough information to answer reliably.",
                "verdict": "NOT_FOUND",
                "retrieved_doc_ids": [],
                "contexts": [],
                "status": "insufficient_evidence",
                "answer_basis": "insufficient_evidence",
            }

        context = state["assembler"].build(
            hits,
            game_id=active_game_id,
            edition_id=None if relaxed_filters else edition_id,
            expansion_id=None if relaxed_filters else expansion_id,
            base_game_only=False if relaxed_filters else base_game_only,
        )

        context_text = str(context.get("context_text") or "").strip()
        if not context_text and (edition_id or expansion_id or base_game_only):
            context = state["assembler"].build(
                hits,
                game_id=active_game_id,
                edition_id=None,
                expansion_id=None,
                base_game_only=False,
            )
            context_text = str(context.get("context_text") or "").strip()

        if not context_text:
            return {
                "answer": "The retrieved sources do not contain enough information to answer reliably.",
                "verdict": "NOT_FOUND",
                "retrieved_doc_ids": [],
                "contexts": [],
                "status": "insufficient_evidence",
                "answer_basis": "insufficient_evidence",
            }

        generated = generate_answer(
            answer_question,
            context,
            state["answer_adapter"],
            language=language,
        )

        doc_ids: list[str] = []
        for src in context.get("sources", []):
            did = src.get("doc_id")
            if did and did not in doc_ids:
                doc_ids.append(did)
        if not doc_ids:
            for hit in hits:
                did = hit.get("doc_id")
                if did and did not in doc_ids:
                    doc_ids.append(did)

        included_cids = list(context.get("included_chunk_ids") or [])
        hits_by_chunk_id = {h.get("chunk_id"): h for h in hits if h.get("chunk_id")}
        store_by_chunk_id: dict[str, dict[str, Any]] = {}
        chunk_store = getattr(state["assembler"], "chunk_store", None)
        if included_cids and chunk_store is not None and hasattr(chunk_store, "get_many"):
            try:
                for rec in chunk_store.get_many(included_cids):
                    if rec.get("chunk_id"):
                        store_by_chunk_id[rec["chunk_id"]] = rec
            except Exception:
                store_by_chunk_id = {}

        contexts: list[str] = []
        for cid in included_cids:
            chunk = store_by_chunk_id.get(cid) or hits_by_chunk_id.get(cid)
            if chunk and chunk.get("text"):
                contexts.append(str(chunk["text"]).strip())
        if not contexts:
            contexts = [context_text]

        if generated.status == "insufficient_evidence":
            verdict: str | None = "NOT_FOUND"
        else:
            verdict, _ = infer_expected_verdict(generated.answer, "yes_no_verdict")

        return {
            "answer": generated.answer,
            "verdict": verdict,
            "retrieved_doc_ids": doc_ids,
            "contexts": contexts,
            "status": generated.status,
            "answer_basis": generated.answer_basis,
        }

    return _chatbot


def make_local_llama_judge(
    adapter: Any = None,
    model: str = QUERY_REWRITE_MODEL,
) -> Callable[[dict], dict]:
    """Create an offline LLM-as-a-Judge callable using the repo's local GGUF adapter."""
    state = {"adapter": adapter}

    def _call(prompt: str) -> str:
        if state["adapter"] is None:
            from ..generation import LocalAnswerAdapter

            state["adapter"] = LocalAnswerAdapter()
        return state["adapter"].generate(
            system_prompt="You are a strict, impartial JSON-only evaluator.",
            user_prompt=prompt,
            model=model,
            max_output_tokens=256,
            temperature=0.0,
        )

    return lambda payload: _evaluate_with_llm_caller(payload, _call)
