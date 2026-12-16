"""Chatbot evaluation runner, aggregation, baselines, and ablation formatting."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from ..config import MANIFEST_PATH
from .metrics import (
    compute_game_context_match,
    compute_verdict_match,
    load_manifest_game_map,
    mock_judge_fn,
)


def _mean_or_none(values: list[float | None]) -> tuple[float | None, int]:
    valid = [float(v) for v in values if v is not None]
    if not valid:
        return None, 0
    return round(sum(valid) / len(valid), 4), len(valid)


def _aggregate_group(rows: list[dict]) -> dict:
    corr_mean, corr_n = _mean_or_none([r.get("answer_correctness") for r in rows])
    verd_mean, verd_n = _mean_or_none([r.get("verdict_accuracy") for r in rows])
    faith_mean, faith_n = _mean_or_none([r.get("faithfulness") for r in rows])
    ctx_mean, ctx_n = _mean_or_none([r.get("game_context_match") for r in rows])
    return {
        "total_items": len(rows),
        "answer_correctness": corr_mean,
        "answer_correctness_n": corr_n,
        "verdict_accuracy": verd_mean,
        "verdict_accuracy_n": verd_n,
        "faithfulness": faith_mean,
        "faithfulness_n": faith_n,
        "game_context_match_rate": ctx_mean,
        "game_context_match_n": ctx_n,
    }


def evaluate_chatbot(
    dataset_path: Path,
    chatbot_fn: Callable[[str, str], dict],
    judge_fn: Callable[[dict], dict] | None = None,
    limit: int | None = None,
    manifest_path: Path | None = MANIFEST_PATH,
    system_name: str = "chatbot",
    output_path: Path | None = None,
) -> dict:
    """Evaluate a chatbot callable over an eval JSONL dataset and persist detailed results."""
    dataset_file = Path(dataset_path)
    items = [
        json.loads(line)
        for line in dataset_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if limit is not None:
        items = items[:limit]

    manifest_map = load_manifest_game_map(manifest_path)
    active_judge = judge_fn or mock_judge_fn

    evaluated_items: list[dict] = []
    for item in items:
        q_id = item["id"]
        game_id = item["game_id"]
        question = item["question"]

        bot_error = None
        try:
            pred = chatbot_fn(question, game_id) or {}
        except Exception as exc:
            pred = {}
            bot_error = str(exc)

        pred_answer = str(pred.get("answer") or "").strip()
        pred_verdict = pred.get("verdict")
        retrieved_doc_ids = list(pred.get("retrieved_doc_ids") or [])
        contexts = list(pred.get("contexts") or [])

        verdict_score = compute_verdict_match(pred_verdict, item.get("expected_verdict"))
        ctx_match_score = compute_game_context_match(retrieved_doc_ids, game_id, manifest_map)

        if bot_error:
            judge_out = {
                "answer_correctness": 0.0,
                "correctness_reason": f"Chatbot error: {bot_error}",
                "faithfulness": 0.0 if contexts else None,
                "faithfulness_reason": f"Chatbot error: {bot_error}" if contexts else None,
            }
        else:
            judge_out = active_judge(
                {
                    "id": q_id,
                    "game_id": game_id,
                    "game_name": item.get("game_name", game_id),
                    "question": question,
                    "ground_truth_answer": item["ground_truth_answer"],
                    "predicted_answer": pred_answer,
                    "contexts": contexts,
                }
            )

        evaluated_items.append(
            {
                "id": q_id,
                "game_id": game_id,
                "game_name": item.get("game_name", game_id),
                "question_type": item.get("question_type", "rule_explanation"),
                "question_title": item.get("question_title", ""),
                "expected_verdict": item.get("expected_verdict"),
                "predicted_verdict": pred_verdict,
                "ground_truth_answer": item["ground_truth_answer"],
                "predicted_answer": pred_answer,
                "retrieved_doc_ids": retrieved_doc_ids,
                "answer_correctness": judge_out.get("answer_correctness"),
                "correctness_reason": judge_out.get("correctness_reason"),
                "verdict_accuracy": verdict_score,
                "faithfulness": judge_out.get("faithfulness"),
                "faithfulness_reason": judge_out.get("faithfulness_reason"),
                "game_context_match": ctx_match_score,
                "error": bot_error,
            }
        )

    by_type_groups: dict[str, list[dict]] = defaultdict(list)
    by_game_groups: dict[str, list[dict]] = defaultdict(list)
    for row in evaluated_items:
        by_type_groups[row["question_type"]].append(row)
        by_game_groups[row["game_id"]].append(row)

    lowest_sorted = sorted(
        evaluated_items,
        key=lambda r: (
            999.0 if r["answer_correctness"] is None else float(r["answer_correctness"]),
            999.0 if r["verdict_accuracy"] is None else float(r["verdict_accuracy"]),
        ),
    )
    lowest_5 = [
        {
            "id": r["id"],
            "game_id": r["game_id"],
            "question_title": r["question_title"],
            "answer_correctness": r["answer_correctness"],
            "verdict_accuracy": r["verdict_accuracy"],
            "correctness_reason": r["correctness_reason"],
        }
        for r in lowest_sorted[:5]
    ]

    results = {
        "system_name": system_name,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_path": str(dataset_file),
        "overall": _aggregate_group(evaluated_items),
        "by_question_type": {k: _aggregate_group(v) for k, v in sorted(by_type_groups.items())},
        "by_game": {k: _aggregate_group(v) for k, v in sorted(by_game_groups.items())},
        "lowest_scoring_cases": lowest_5,
        "items": evaluated_items,
    }

    target_out = Path(output_path) if output_path else (dataset_file.parent / f"results_{system_name}.json")
    target_out.parent.mkdir(parents=True, exist_ok=True)
    target_out.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return results


def dummy_baseline_fn(question: str, game_id: str) -> dict:
    """Naive baseline returning an ungrounded generic fallback without retrieval."""
    del question
    return {
        "answer": f"For {game_id}, please refer to the official rulebook as I cannot verify this rule.",
        "verdict": "NOT_FOUND",
        "retrieved_doc_ids": [],
        "contexts": [],
    }


def make_oracle_chatbot_fn(
    dataset_path: Path,
    manifest_path: Path | None = MANIFEST_PATH,
) -> Callable[[str, str], dict]:
    """Create a sanity-check oracle chatbot returning ground truth and a matching game doc_id."""
    rows = [
        json.loads(line)
        for line in Path(dataset_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_key = {(r["question"], r["game_id"]): r for r in rows}

    game_to_doc: dict[str, str] = {}
    if manifest_path and Path(manifest_path).exists():
        for line in Path(manifest_path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            m = json.loads(line)
            gid = m.get("game_id")
            if gid and (gid not in game_to_doc or m.get("doc_type") == "base_rules"):
                game_to_doc[gid] = m["doc_id"]

    def _oracle(question: str, game_id: str) -> dict:
        item = by_key[(question, game_id)]
        doc_id = game_to_doc.get(game_id, f"{game_id}__game-rules")
        gt = item["ground_truth_answer"]
        return {
            "answer": gt,
            "verdict": item.get("expected_verdict"),
            "retrieved_doc_ids": [doc_id],
            "contexts": [gt],
        }

    return _oracle


def _fmt_metric(val: float | None, n: int) -> str:
    if val is None or n == 0:
        return "   N/A   "
    return f"{val:6.3f}({n})"


def format_eval_summary(results: dict) -> str:
    """Format an evaluation report dictionary into clean human-readable tables."""
    ov = results["overall"]
    lines = [
        "=" * 78,
        f"EVALUATION SUMMARY — {results['system_name']}",
        "=" * 78,
        f"Dataset : {results['dataset_path']} (items={ov['total_items']})",
        f"Overall : AnswerCorrectness={ov['answer_correctness']} (n={ov['answer_correctness_n']}) | "
        f"VerdictAcc={ov['verdict_accuracy']} (n={ov['verdict_accuracy_n']}) | "
        f"Faithfulness={ov['faithfulness']} (n={ov['faithfulness_n']}) | "
        f"GameMatch={ov['game_context_match_rate']} (n={ov['game_context_match_n']})",
        "-" * 78,
        "By Question Type:",
    ]
    for qtype, stats in results["by_question_type"].items():
        lines.append(
            f"  {qtype:18s} | n={stats['total_items']:3d} | "
            f"Corr={_fmt_metric(stats['answer_correctness'], stats['answer_correctness_n'])} | "
            f"Verd={_fmt_metric(stats['verdict_accuracy'], stats['verdict_accuracy_n'])} | "
            f"Faith={_fmt_metric(stats['faithfulness'], stats['faithfulness_n'])}"
        )

    lines.append("-" * 78)
    lines.append("By Game:")
    for gid, stats in results["by_game"].items():
        lines.append(
            f"  {gid:18s} | n={stats['total_items']:3d} | "
            f"Corr={_fmt_metric(stats['answer_correctness'], stats['answer_correctness_n'])} | "
            f"Verd={_fmt_metric(stats['verdict_accuracy'], stats['verdict_accuracy_n'])} | "
            f"GameMatch={_fmt_metric(stats['game_context_match_rate'], stats['game_context_match_n'])}"
        )

    lines.append("-" * 78)
    lines.append("Lowest Scoring Cases (Top 5):")
    for case in results["lowest_scoring_cases"]:
        lines.append(
            f"  [{case['id']} | {case['game_id']}] corr={case['answer_correctness']} "
            f"verd={case['verdict_accuracy']} | {case['question_title'][:55]}"
        )
        lines.append(f"      Reason: {case['correctness_reason']}")
    lines.append("=" * 78)
    return "\n".join(lines)


def format_comparison_table(result_paths: list[Path]) -> str:
    """Format an Ablation Study side-by-side comparison table from multiple results JSON files."""
    lines = [
        "=" * 84,
        "ABLATION STUDY COMPARISON",
        "=" * 84,
        f"{'System Name':24s} {'N':>4s} {'AnsCorr':>10s} {'VerdictAcc':>12s} {'Faithful':>11s} {'GameMatch':>11s}",
        "-" * 84,
    ]
    for path in result_paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        ov = data["overall"]

        def _f(v: float | None) -> str:
            return f"{v:.3f}" if v is not None else "N/A"

        lines.append(
            f"{data['system_name']:24s} "
            f"{ov['total_items']:4d} "
            f"{_f(ov['answer_correctness']):>10s} "
            f"{_f(ov['verdict_accuracy']):>12s} "
            f"{_f(ov['faithfulness']):>11s} "
            f"{_f(ov['game_context_match_rate']):>11s}"
        )
    lines.append("=" * 84)
    return "\n".join(lines)
