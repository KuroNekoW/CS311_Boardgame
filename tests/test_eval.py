"""Offline unit tests for forum Q&A normalization, eval metrics, evaluator, and RAG adapter."""

from __future__ import annotations

import json
from pathlib import Path

from boardgame_rag.evaluation.crawl_forum_qa import (
    StackExchangeQACrawler,
    classify_question_type,
    clean_se_html_to_text,
    has_image_dependency,
    infer_expected_verdict,
    is_rules_question,
)
from boardgame_rag.evaluation.evaluator import evaluate_chatbot, format_comparison_table
from boardgame_rag.evaluation.metrics import (
    compute_game_context_match,
    compute_verdict_match,
    parse_judge_json,
)
from boardgame_rag.evaluation.rag_adapter import make_rag_chatbot_fn


def test_clean_se_html_and_image_detection() -> None:
    raw = "<p>Can I build a road &amp; a settlement?</p><ul><li>Item 1</li><li>Item 2</li></ul>"
    text = clean_se_html_to_text(raw)
    assert "Can I build a road & a settlement?" in text
    assert "- Item 1" in text
    assert not has_image_dependency(raw, text)

    img_html = '<p>Look at this board:</p><img src="https://i.stack.imgur.com/abc.png" />'
    assert has_image_dependency(img_html, "Look at this board:")
    assert has_image_dependency(
        "<p>Is this legal as shown in this picture?</p>",
        "Is this legal as shown in this picture?",
    )


def test_is_rules_question_filtering() -> None:
    assert is_rules_question(["catan", "trading"], "Does a player win Catan if they forget to count points?")
    assert not is_rules_question(["catan", "house-rules"], "How do you make Catan work for 2 players?")
    assert not is_rules_question(["catan", "strategy"], "In Catan, what is your opening move?")
    assert not is_rules_question(["catan"], "What is the best strategy to overcome bad placement?")
    assert not is_rules_question(["7-wonders"], "Is there much strategy and planning in 7-Wonders or is mostly luck?")
    assert not is_rules_question(["dominion"], 'How can I beat "Big Money" in Dominion?')
    assert not is_rules_question(["7-wonders"], "Where can I find the rules for 7 Wonders and its expansions?")
    assert not is_rules_question(["dominion"], "Some question?", "What strategies should we use?")


def test_build_dataset_incremental_extend(tmp_path: Path) -> None:
    out_file = tmp_path / "eval_dataset.jsonl"
    existing = [
        {
            "id": "se_001",
            "game_id": "catan",
            "game_name": "Catan",
            "source_url": "https://boardgames.stackexchange.com/questions/1",
            "question_title": "Q1",
            "question": "Q1 body",
            "ground_truth_answer": "A1 body",
            "answer_score": 10,
            "is_accepted": True,
            "question_type": "yes_no_verdict",
            "expected_verdict": "YES",
            "needs_manual_review": False,
        },
        {
            "id": "se_002",
            "game_id": "dominion",
            "game_name": "Dominion",
            "source_url": "https://boardgames.stackexchange.com/questions/2",
            "question_title": "Q2",
            "question": "Q2 body",
            "ground_truth_answer": "A2 body",
            "answer_score": 9,
            "is_accepted": True,
            "question_type": "rule_explanation",
            "expected_verdict": None,
            "needs_manual_review": False,
        },
    ]
    out_file.write_text("\n".join(json.dumps(x) for x in existing) + "\n", encoding="utf-8")

    crawler = StackExchangeQACrawler(output_dir=tmp_path)
    fake_pools = {
        "catan": [
            {**existing[0]},
            {
                "game_id": "catan",
                "game_name": "Catan",
                "source_url": "https://boardgames.stackexchange.com/questions/3",
                "question_title": "Q3",
                "question": "Q3 body",
                "ground_truth_answer": "A3 body",
                "answer_score": 8,
                "is_accepted": True,
                "question_type": "yes_no_verdict",
                "expected_verdict": "NO",
                "needs_manual_review": False,
            },
        ],
        "dominion": [
            {
                "game_id": "dominion",
                "game_name": "Dominion",
                "source_url": "https://boardgames.stackexchange.com/questions/4",
                "question_title": "Q4",
                "question": "Q4 body",
                "ground_truth_answer": "A4 body",
                "answer_score": 7,
                "is_accepted": True,
                "question_type": "rule_explanation",
                "expected_verdict": None,
                "needs_manual_review": False,
            },
            {
                "game_id": "dominion",
                "game_name": "Dominion",
                "source_url": "https://boardgames.stackexchange.com/questions/5",
                "question_title": "Q5",
                "question": "Q5 body",
                "ground_truth_answer": "A5 body",
                "answer_score": 6,
                "is_accepted": True,
                "question_type": "rule_explanation",
                "expected_verdict": None,
                "needs_manual_review": False,
            },
        ],
    }
    crawler.fetch_game_qa = lambda gid, **kwargs: fake_pools.get(gid, [])  # type: ignore[method-assign]

    summary = crawler.build_dataset(
        game_ids=["catan", "dominion"],
        target_count=5,
        per_game_cap=3,
        output_path=out_file,
        extend_existing=True,
    )
    assert summary["existing_items_kept"] == 2
    assert summary["new_items_added"] == 3
    assert summary["total_items"] == 5

    rows = [json.loads(line) for line in out_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [r["id"] for r in rows] == ["se_001", "se_002", "se_003", "se_004", "se_005"]
    assert len({r["source_url"] for r in rows}) == 5


def test_question_type_and_verdict_inference() -> None:
    assert classify_question_type("Does a player win Catan if they forget?", "Body text") == "yes_no_verdict"
    assert classify_question_type("In Catan, can I trade with myself?", "Body text") == "yes_no_verdict"
    assert classify_question_type("How is longest road calculated?", "Body text") == "rule_explanation"

    assert infer_expected_verdict("Yes, you win immediately on your turn.", "yes_no_verdict") == ("YES", False)
    assert infer_expected_verdict("No, you cannot give away resource cards.", "yes_no_verdict") == ("NO", False)
    assert infer_expected_verdict("It depends on whether the card is played before rolling.", "yes_no_verdict") == (
        "CONDITIONAL",
        True,
    )
    assert infer_expected_verdict("Players earn 2 VP for the longest road.", "rule_explanation") == (None, False)


def test_parse_judge_json() -> None:
    p1 = parse_judge_json('{"score": 1.0, "reason": "Matches reference completely."}')
    assert p1["parse_error"] is False
    assert p1["score"] == 1.0

    p2 = parse_judge_json('```json\n{"score": 0.65, "reason": "Mostly right."}\n```', snap_to_half=True)
    assert p2["parse_error"] is False
    assert p2["score"] == 0.5

    p3 = parse_judge_json("Not valid json at all")
    assert p3["parse_error"] is True
    assert p3["score"] is None


def test_verdict_and_game_context_metrics() -> None:
    assert compute_verdict_match("YES", "YES") == 1.0
    assert compute_verdict_match("allowed", "YES") == 1.0
    assert compute_verdict_match("not_allowed", "NO") == 1.0
    assert compute_verdict_match("NO", "YES") == 0.0
    assert compute_verdict_match("YES", None) is None

    manifest_map = {
        "catan__game-rules": "catan",
        "catan__faq": "catan",
        "wingspan__game-rules": "wingspan",
    }
    assert compute_game_context_match(["catan__game-rules", "catan__faq"], "catan", manifest_map) == 1.0
    assert compute_game_context_match(["catan__game-rules", "wingspan__game-rules"], "catan", manifest_map) == 0.0
    assert compute_game_context_match([], "catan", manifest_map) is None


def test_evaluate_chatbot_end_to_end(tmp_path: Path) -> None:
    dataset_path = tmp_path / "eval_dataset.jsonl"
    items = [
        {
            "id": "se_001",
            "game_id": "catan",
            "game_name": "Catan",
            "question_title": "Can I win during another player's turn?",
            "question": "Can I win Catan during another player's turn?",
            "ground_truth_answer": "No, you can only win on your own turn.",
            "question_type": "yes_no_verdict",
            "expected_verdict": "NO",
        },
        {
            "id": "se_002",
            "game_id": "wingspan",
            "game_name": "Wingspan",
            "question_title": "How many rounds are in Wingspan?",
            "question": "How many rounds are in a game of Wingspan?",
            "ground_truth_answer": "Wingspan is played over 4 rounds.",
            "question_type": "rule_explanation",
            "expected_verdict": None,
        },
    ]
    dataset_path.write_text("\n".join(json.dumps(x) for x in items) + "\n", encoding="utf-8")

    manifest_path = tmp_path / "manifest.jsonl"
    manifest_path.write_text(
        "\n".join(
            [
                json.dumps({"doc_id": "catan__faq", "game_id": "catan"}),
                json.dumps({"doc_id": "wingspan__game-rules", "game_id": "wingspan"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    def fake_chatbot(question: str, game_id: str) -> dict:
        del question
        if game_id == "catan":
            return {
                "answer": "No, you can only win on your own turn.",
                "verdict": "NO",
                "retrieved_doc_ids": ["catan__faq"],
                "contexts": ["You can only win during your turn."],
            }
        return {
            "answer": "Wrong answer about birds.",
            "verdict": None,
            "retrieved_doc_ids": ["catan__faq"],
            "contexts": ["Wingspan is played over 4 rounds."],
        }

    def fake_judge(payload: dict) -> dict:
        if payload["game_id"] == "catan":
            return {
                "answer_correctness": 1.0,
                "correctness_reason": "Exact ruling match.",
                "faithfulness": 1.0,
                "faithfulness_reason": "Supported by context.",
            }
        return {
            "answer_correctness": 0.0,
            "correctness_reason": "Did not state 4 rounds.",
            "faithfulness": 0.0,
            "faithfulness_reason": "Unsupported claim.",
        }

    out_path = tmp_path / "results_test_rag.json"
    res = evaluate_chatbot(
        dataset_path=dataset_path,
        chatbot_fn=fake_chatbot,
        judge_fn=fake_judge,
        manifest_path=manifest_path,
        system_name="test_rag",
        output_path=out_path,
    )

    assert out_path.exists()
    assert res["overall"]["total_items"] == 2
    assert res["overall"]["answer_correctness"] == 0.5
    assert res["overall"]["verdict_accuracy"] == 1.0
    assert res["overall"]["verdict_accuracy_n"] == 1
    assert res["overall"]["faithfulness"] == 0.5
    assert res["overall"]["game_context_match_rate"] == 0.5
    assert res["lowest_scoring_cases"][0]["id"] == "se_002"

    table = format_comparison_table([out_path])
    assert "test_rag" in table


def test_rag_adapter_integration_and_empty_hits() -> None:
    calls: list[dict] = []

    class FakeRetriever:
        def __init__(self, hits):
            self._hits = hits

        def retrieve(self, query, **kwargs):
            calls.append({"query": query, **kwargs})
            return self._hits

    class FakeAssembler:
        def build(self, hits, **kwargs):
            del kwargs
            return {
                "context_text": f"[S1]\n{hits[0]['text']}",
                "sources": [{"source_id": "S1", "doc_id": hits[0]["doc_id"]}],
                "included_chunk_ids": [hits[0]["chunk_id"]],
                "warnings": [],
            }

    class FakeAnswerAdapter:
        def generate(self, **kwargs):
            del kwargs
            return json.dumps(
                {
                    "status": "answered",
                    "answer_basis": "direct_rule",
                    "answer": "No, you cannot win during another player's turn [S1].",
                    "claims": ["You can only win on your own turn."],
                    "citations": ["S1"],
                    "caveats": [],
                    "clarification_question": None,
                }
            )

    hit = {
        "chunk_id": "c1",
        "doc_id": "catan__faq",
        "text": "You can only win during your turn.",
    }
    rag_fn = make_rag_chatbot_fn(
        limit=5,
        dense_only=True,
        rerank=False,
        use_game_filter=False,
        retriever=FakeRetriever([hit]),
        assembler=FakeAssembler(),
        answer_adapter=FakeAnswerAdapter(),
    )

    out = rag_fn("Can I win out of turn?", "catan")
    assert out["verdict"] == "NO"
    assert out["retrieved_doc_ids"] == ["catan__faq"]
    assert out["contexts"] == ["You can only win during your turn."]
    assert calls[0]["dense_only"] is True
    assert calls[0]["rerank"] is False
    assert calls[0]["game_id"] is None

    # Empty retrieval should degrade gracefully instead of raising ValueError
    empty_fn = make_rag_chatbot_fn(
        retriever=FakeRetriever([]),
        assembler=FakeAssembler(),
        answer_adapter=FakeAnswerAdapter(),
    )
    empty_out = empty_fn("Unknown rule question?", "catan")
    assert empty_out["verdict"] == "NOT_FOUND"
    assert empty_out["status"] == "insufficient_evidence"
    assert empty_out["retrieved_doc_ids"] == []


def test_adaptive_retrieve_empty_multistep_relaxes_filters() -> None:
    from boardgame_rag.retrieval import adaptive_retrieve

    class FakeRetriever:
        def __init__(self, handler):
            self._handler = handler
            self.calls: list[dict] = []

        def retrieve(self, query: str, **kwargs):
            self.calls.append({"query": query, **kwargs})
            return self._handler(query, kwargs)

    # Empty round-1 + multi-step question must prioritize relaxing sub-filters.
    def _empty_then_ok(query: str, kw: dict):
        del query
        if kw.get("base_game_only"):
            return []
        return [{"chunk_id": "catan__c1", "text": "Wheat rule", "rerank_score": 1.1, "retrieval_score": 0.9}]

    r1 = FakeRetriever(_empty_then_ok)
    hits1, meta1 = adaptive_retrieve(
        r1,
        "Which of the 5 resources in Settlers of Catan is most important? Why do players trade it?",
        limit=7,
        game_id="catan",
        edition_id="2020",
        expansion_id="ck",
        rerank=True,
        base_game_only=True,
    )
    assert len(hits1) == 1
    assert meta1["reason"] == "no_hits"
    assert meta1["relaxed_filters"] is True
    assert r1.calls[-1]["base_game_only"] is False
    assert r1.calls[-1]["edition_id"] is None
    assert r1.calls[-1]["expansion_id"] is None

    # Low rerank with non-empty round-1 must preserve base_game_only=True.
    r2 = FakeRetriever(
        lambda q, kw: [{"chunk_id": "g__base", "text": "base hit", "rerank_score": -0.5, "retrieval_score": 0.4}]
    )
    _, meta2 = adaptive_retrieve(
        r2,
        "How does scoring work?",
        limit=7,
        game_id="catan",
        rerank=True,
        base_game_only=True,
    )
    assert meta2["reason"] == "low_rerank_score"
    assert meta2["relaxed_filters"] is False
    assert r2.calls[-1]["base_game_only"] is True


def test_generate_answer_language_prompts_and_citation_sanitization() -> None:
    import re
    from boardgame_rag.generation.generator import (
        ANSWER_SYSTEM_PROMPT,
        ANSWER_SYSTEM_PROMPT_EN,
        generate_answer,
        get_answer_system_prompt,
    )

    vi_diacritics = re.compile(r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", re.I)
    assert get_answer_system_prompt("en") == ANSWER_SYSTEM_PROMPT_EN
    assert get_answer_system_prompt("vi") == ANSWER_SYSTEM_PROMPT
    assert not vi_diacritics.search(ANSWER_SYSTEM_PROMPT_EN)
    assert "Few-Shot Exemplars" in ANSWER_SYSTEM_PROMPT

    captured: dict = {}

    class StubAdapter:
        def generate(self, **kwargs):
            captured.update(kwargs)
            return (
                "<think>internal reasoning</think>\n```json\n"
                + json.dumps(
                    {
                        "status": "answered",
                        "answer_basis": "direct_rule",
                        "answer": "No, you cannot stack Draw Two [S1].",
                        "claims": ["Cannot stack Draw Two [S1]."],
                        "citations": ["S1", "S9"],
                        "caveats": [],
                        "clarification_question": None,
                    }
                )
                + "\n```"
            )

    res = generate_answer(
        "Can I stack Draw Two?",
        {"context_text": "[S1] Base rules forbid stacking.", "sources": [{"source_id": "S1"}], "warnings": []},
        StubAdapter(),
        language="en",
    )
    assert captured["system_prompt"] == ANSWER_SYSTEM_PROMPT_EN
    assert res.citations == ["S1"]
    assert any("S9" in c for c in res.caveats)


def test_calibrated_judge_prompt_rubric() -> None:
    from boardgame_rag.evaluation.metrics import build_correctness_judge_prompt

    prompt = build_correctness_judge_prompt(
        "Do you lose points for uncompleted tickets?",
        "Yes, you subtract uncompleted tickets.",
        "The retrieved sources do not contain enough information.",
        "Ticket to Ride",
    )
    assert "refuses/abstains" in prompt
    assert "Do NOT collapse partially correct answers down to 0.0" in prompt
