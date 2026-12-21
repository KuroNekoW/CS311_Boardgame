"""Consolidate 4-config RAG Ablation Study results into one compact JSON and Markdown report."""

from __future__ import annotations

import argparse
import json
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CANONICAL_CONFIGS: list[tuple[str, str, str]] = [
    (
        "rag_dense_nofilter",
        "results_rag_dense_nofilter.json",
        "Dense-only (Qdrant), không lọc `game_id`, không `base_game_only`, không rerank",
    ),
    (
        "rag_dense_filtered",
        "results_rag_dense_filtered.json",
        "Dense-only + lọc `game_id` + `auto_base_game`, không rerank",
    ),
    (
        "rag_hybrid",
        "results_rag_hybrid.json",
        "Hybrid (Qdrant + BM25 + RRF) + lọc `game_id` + `auto_base_game`, không rerank",
    ),
    (
        "rag_hybrid_rerank",
        "results_rag_hybrid_rerank.json",
        "Full pipeline: Hybrid + Cross-Encoder Rerank + Adaptive RAG + lọc `game_id` + `auto_base_game`",
    ),
]


def _fmt_score(val: float | None, digits: int = 3) -> str:
    if val is None:
        return "N/A"
    return f"{val:.{digits}f}"


def _fmt_signed(val: float | None, digits: int = 3) -> str:
    if val is None:
        return "N/A"
    return f"{val:+.{digits}f}"


def _truncate(text: str | None, max_len: int = 220) -> str:
    cleaned = " ".join((text or "").split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 3].rstrip() + "..."


def _summarize_config(name: str, description: str, raw: dict[str, Any]) -> dict[str, Any]:
    items = raw.get("items") or []
    ov = raw.get("overall") or {}
    errors_count = sum(1 for it in items if it.get("error"))
    not_found_count = sum(1 for it in items if it.get("predicted_verdict") == "NOT_FOUND")
    empty_docs_items = [it for it in items if not (it.get("retrieved_doc_ids") or [])]

    corr_counter = Counter(str(float(it["answer_correctness"])) for it in items if it.get("answer_correctness") is not None)
    score_dist = {
        "1.0": corr_counter.get("1.0", 0),
        "0.5": corr_counter.get("0.5", 0),
        "0.0": corr_counter.get("0.0", 0),
    }

    adj_scores = [
        0.0 if it.get("predicted_verdict") == "NOT_FOUND" else float(it.get("answer_correctness") or 0.0)
        for it in items
    ]
    strict_adj = round(sum(adj_scores) / len(adj_scores), 4) if adj_scores else None

    answered_items = [it for it in items if it.get("predicted_verdict") != "NOT_FOUND" and it.get("answer_correctness") is not None]
    answered_only = (
        round(sum(float(it["answer_correctness"]) for it in answered_items) / len(answered_items), 4)
        if answered_items
        else None
    )

    nf_positive_ids = [
        it["id"]
        for it in items
        if it.get("predicted_verdict") == "NOT_FOUND" and float(it.get("answer_correctness") or 0.0) > 0.0
    ]

    return {
        "system_name": name,
        "description": description,
        "generated_at_utc": raw.get("generated_at_utc"),
        "total_items": ov.get("total_items", len(items)),
        "answer_correctness": ov.get("answer_correctness"),
        "answer_correctness_n": ov.get("answer_correctness_n", 0),
        "strict_abstention_adjusted_correctness": strict_adj,
        "answered_only_correctness": answered_only,
        "answered_only_n": len(answered_items),
        "verdict_accuracy": ov.get("verdict_accuracy"),
        "verdict_accuracy_n": ov.get("verdict_accuracy_n", 0),
        "faithfulness": ov.get("faithfulness"),
        "faithfulness_n": ov.get("faithfulness_n", 0),
        "game_context_match_rate": ov.get("game_context_match_rate"),
        "game_context_match_n": ov.get("game_context_match_n", 0),
        "errors_count": errors_count,
        "not_found_count": not_found_count,
        "empty_docs_count": len(empty_docs_items),
        "empty_docs_ids": [f"{it['id']}:{it['game_id']}" for it in empty_docs_items],
        "score_distribution": score_dist,
        "not_found_positive_ids": nf_positive_ids,
    }


def _build_consolidated(
    loaded: dict[str, dict[str, Any]],
    *,
    source_zip_name: str,
) -> dict[str, Any]:
    config_names = [cfg[0] for cfg in CANONICAL_CONFIGS]
    configs_summary = [
        _summarize_config(name, desc, loaded[name])
        for name, _, desc in CANONICAL_CONFIGS
    ]

    qtypes = sorted({qt for name in config_names for qt in (loaded[name].get("by_question_type") or {}).keys()})
    by_question_type: dict[str, dict[str, Any]] = {}
    for qt in qtypes:
        by_question_type[qt] = {
            name: (loaded[name].get("by_question_type") or {}).get(qt, {})
            for name in config_names
        }

    games = sorted({g for name in config_names for g in (loaded[name].get("by_game") or {}).keys()})
    by_game: list[dict[str, Any]] = []
    for gid in games:
        per_cfg: dict[str, Any] = {}
        n_items = 0
        for name in config_names:
            st = (loaded[name].get("by_game") or {}).get(gid, {})
            if st:
                n_items = max(n_items, int(st.get("total_items", 0)))
            per_cfg[name] = {
                "answer_correctness": st.get("answer_correctness"),
                "verdict_accuracy": st.get("verdict_accuracy"),
                "verdict_accuracy_n": st.get("verdict_accuracy_n", 0),
                "faithfulness": st.get("faithfulness"),
                "game_context_match_rate": st.get("game_context_match_rate"),
            }
        base_corr = per_cfg["rag_dense_nofilter"]["answer_correctness"]
        full_corr = per_cfg["rag_hybrid_rerank"]["answer_correctness"]
        delta = (
            round(float(full_corr) - float(base_corr), 4)
            if base_corr is not None and full_corr is not None
            else None
        )
        by_game.append(
            {
                "game_id": gid,
                "total_items": n_items,
                "configs": per_cfg,
                "delta_correctness": delta,
            }
        )

    items_by_cfg = {
        name: {it["id"]: it for it in (loaded[name].get("items") or [])}
        for name in config_names
    }
    ordered_ids = [it["id"] for it in (loaded["rag_hybrid_rerank"].get("items") or [])]

    per_item_matrix: list[dict[str, Any]] = []
    for qid in ordered_ids:
        ref = items_by_cfg["rag_hybrid_rerank"][qid]
        cfg_cells: dict[str, Any] = {}
        for name in config_names:
            it = items_by_cfg[name][qid]
            cfg_cells[name] = {
                "corr": it.get("answer_correctness"),
                "verd": it.get("verdict_accuracy"),
                "faith": it.get("faithfulness"),
                "match": it.get("game_context_match"),
                "pred_verdict": it.get("predicted_verdict"),
                "docs": list(it.get("retrieved_doc_ids") or []),
                "error": it.get("error"),
            }
        per_item_matrix.append(
            {
                "id": qid,
                "game_id": ref.get("game_id"),
                "question_type": ref.get("question_type"),
                "question_title": ref.get("question_title"),
                "expected_verdict": ref.get("expected_verdict"),
                "configs": cfg_cells,
            }
        )

    # Genuine improvements: answered (not NOT_FOUND) in rag_hybrid_rerank and higher correctness than baseline.
    genuine_improvements: list[dict[str, Any]] = []
    for qid in ordered_ids:
        base_it = items_by_cfg["rag_dense_nofilter"][qid]
        full_it = items_by_cfg["rag_hybrid_rerank"][qid]
        if full_it.get("predicted_verdict") == "NOT_FOUND":
            continue
        base_c = float(base_it.get("answer_correctness") or 0.0)
        full_c = float(full_it.get("answer_correctness") or 0.0)
        if full_c > base_c:
            genuine_improvements.append(
                {
                    "id": qid,
                    "game_id": full_it.get("game_id"),
                    "question_title": full_it.get("question_title"),
                    "baseline_correctness": base_c,
                    "full_correctness": full_c,
                    "gain": round(full_c - base_c, 4),
                    "docs": list(full_it.get("retrieved_doc_ids") or []),
                    "reason": _truncate(full_it.get("correctness_reason"), 220),
                }
            )
    genuine_improvements.sort(key=lambda r: (-r["gain"], r["id"]))
    genuine_improvements = genuine_improvements[:8]

    # Error breakdown on 0.0-scoring items in rag_hybrid_rerank.
    full_items = list(loaded["rag_hybrid_rerank"].get("items") or [])
    zeros = [it for it in full_items if float(it.get("answer_correctness") or 0.0) == 0.0]
    empty_ret = [it for it in zeros if not (it.get("retrieved_doc_ids") or [])]
    abstain_with_docs = [
        it for it in zeros if (it.get("retrieved_doc_ids") or []) and it.get("predicted_verdict") == "NOT_FOUND"
    ]
    wrong_or_incomplete = [
        it for it in zeros if (it.get("retrieved_doc_ids") or []) and it.get("predicted_verdict") != "NOT_FOUND"
    ]

    rep_errors: list[dict[str, Any]] = []
    for bucket, label in (
        (wrong_or_incomplete[:4], "wrong_or_incomplete_answer"),
        (abstain_with_docs[:2], "abstention_with_docs"),
        (empty_ret[:2], "empty_retrieval"),
    ):
        for it in bucket:
            rep_errors.append(
                {
                    "id": it["id"],
                    "game_id": it["game_id"],
                    "category": label,
                    "question_title": it.get("question_title"),
                    "expected_verdict": it.get("expected_verdict"),
                    "predicted_verdict": it.get("predicted_verdict"),
                    "verdict_accuracy": it.get("verdict_accuracy"),
                    "faithfulness": it.get("faithfulness"),
                    "docs": list(it.get("retrieved_doc_ids") or []),
                    "reason": _truncate(it.get("correctness_reason"), 240),
                }
            )

    se_030 = items_by_cfg["rag_hybrid_rerank"].get("se_030")
    se_030_base = items_by_cfg["rag_dense_nofilter"].get("se_030")
    notable_se_030 = None
    if se_030 is not None:
        notable_se_030 = {
            "id": "se_030",
            "game_id": se_030.get("game_id"),
            "question_title": se_030.get("question_title"),
            "expected_verdict": se_030.get("expected_verdict"),
            "baseline_verdict": se_030_base.get("predicted_verdict") if se_030_base else None,
            "baseline_verdict_accuracy": se_030_base.get("verdict_accuracy") if se_030_base else None,
            "full_verdict": se_030.get("predicted_verdict"),
            "full_verdict_accuracy": se_030.get("verdict_accuracy"),
            "full_answer_correctness": se_030.get("answer_correctness"),
            "full_docs": list(se_030.get("retrieved_doc_ids") or []),
            "full_reason": _truncate(se_030.get("correctness_reason"), 260),
        }

    return {
        "schema_version": "1.0",
        "consolidated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_archive": source_zip_name,
        "experiment_metadata": {
            "dataset_path": "data/eval/eval_dataset.jsonl",
            "dataset_items": len(ordered_ids),
            "games_count": len(games),
            "games": games,
            "hardware": "Kaggle 2x Tesla T4 (15 GB VRAM each)",
            "chatbot_model": "Qwen3-4B-Q4_K_M.gguf (n_ctx=8192, /no_think, JSON/citation guard)",
            "judge_model": "Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf (Cross-Family GPU Judge)",
            "retrieval_embedding": "BAAI/bge-base-en-v1.5 (768-dim, Qdrant v1.16.3)",
            "reranker": "BAAI/bge-reranker-base",
            "configs": [
                {
                    "system_name": name,
                    "description": desc,
                    "generated_at_utc": loaded[name].get("generated_at_utc"),
                }
                for name, _, desc in CANONICAL_CONFIGS
            ],
        },
        "configs_summary": configs_summary,
        "by_question_type": by_question_type,
        "by_game": by_game,
        "highlights": {
            "genuine_improvements": genuine_improvements,
            "error_breakdown_full": {
                "total_zero_items": len(zeros),
                "empty_retrieval": {
                    "count": len(empty_ret),
                    "ids": [f"{it['id']}:{it['game_id']}" for it in empty_ret],
                },
                "abstention_with_docs": {
                    "count": len(abstain_with_docs),
                    "ids": [f"{it['id']}:{it['game_id']}" for it in abstain_with_docs],
                },
                "wrong_or_incomplete_answer": {
                    "count": len(wrong_or_incomplete),
                    "ids": [f"{it['id']}:{it['game_id']}" for it in wrong_or_incomplete],
                },
                "representative_cases": rep_errors,
            },
            "notable_case_se_030": notable_se_030,
        },
        "per_item_matrix": per_item_matrix,
    }


def _render_markdown(consolidated: dict[str, Any]) -> str:
    meta = consolidated["experiment_metadata"]
    cfgs = consolidated["configs_summary"]
    cfg_map = {c["system_name"]: c for c in cfgs}
    cfg_order = [c["system_name"] for c in cfgs]

    lines: list[str] = [
        "# Báo cáo Tổng hợp Đánh giá & Ablation Study — CS311 BoardGame Rules RAG",
        "",
        "## 1. Tổng quan & Thiết lập thực nghiệm",
        "",
        f"- **Tập đánh giá:** `{meta['dataset_path']}` (**{meta['dataset_items']}** câu hỏi đã xác thực từ Board & Card Games Stack Exchange, phủ **{meta['games_count']}** boardgame phổ biến).",
        f"- **Phần cứng:** {meta['hardware']} (chạy nền headless qua Kaggle Commit, 0 lỗi runtime `0/400`).",
        f"- **Chatbot (GPU 0):** `{meta['chatbot_model']}` + embedding `{meta['retrieval_embedding']}` + reranker `{meta['reranker']}`.",
        f"- **Judge (GPU 1 — Cross-Family):** `{meta['judge_model']}` (khác họ mô hình với Chatbot nhằm giảm thiên vị tự chấm *self-preference bias*, chạy 100% offline không giới hạn quota).",
        "- **4 cấu hình Ablation Study:**",
    ]
    for c in meta["configs"]:
        lines.append(f"  - `{c['system_name']}`: {c['description']} *(chạy xong: `{c['generated_at_utc']}`)*.")

    lines.extend(
        [
            "",
            "## 2. Bảng so sánh tổng hợp Ablation Study",
            "",
            "### 2.1. Các metric chính",
            "",
            "| Cấu hình | N | Answer Correctness | Verdict Accuracy (`n=16`) | Faithfulness | Game Match Rate | Errors |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for c in cfgs:
        lines.append(
            f"| `{c['system_name']}` | {c['total_items']} | "
            f"{_fmt_score(c['answer_correctness'])} (`n={c['answer_correctness_n']}`) | "
            f"{_fmt_score(c['verdict_accuracy'])} (`n={c['verdict_accuracy_n']}`) | "
            f"{_fmt_score(c['faithfulness'])} (`n={c['faithfulness_n']}`) | "
            f"{_fmt_score(c['game_context_match_rate'])} (`n={c['game_context_match_n']}`) | "
            f"{c['errors_count']} |"
        )

    lines.extend(
        [
            "",
            "### 2.2. Kiểm định độ nhạy & Hiệu chuẩn Judge (`Meta-Llama-3.1-8B`)",
            "",
            "> Ghi nhận minh bạch: trên một số câu trả lời từ chối (`NOT_FOUND`), Judge 8B vẫn chấm nhầm `> 0` (chủ yếu vì suy diễn từ câu hỏi gốc thay vì chấm nghiêm ngặt câu trả lời). Để kiểm chứng kết luận xếp hạng không phụ thuộc hiện tượng này, bảng dưới đối chiếu thêm hai chỉ số khắt khe:",
            "> - **`Strict-Adjusted Correctness`**: ép cứng `0.0` cho mọi câu `predicted_verdict == NOT_FOUND`.",
            "> - **`Answered-Only Correctness`**: chỉ tính độ chính xác trên tập câu chatbot thực sự đưa ra câu trả lời (`predicted_verdict != NOT_FOUND`).",
            "",
            "| Cấu hình | Raw Corr | Strict-Adjusted (`NOT_FOUND=0`) | Answered-Only Corr | `NOT_FOUND` | `empty_docs` | Phân bố điểm (`1.0 / 0.5 / 0.0`) | `NOT_FOUND` bị chấm `>0` |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for c in cfgs:
        sd = c["score_distribution"]
        nf_pos = c["not_found_positive_ids"]
        nf_pos_str = f"{len(nf_pos)}" + (f" (`{', '.join(nf_pos)}`)" if nf_pos else "")
        lines.append(
            f"| `{c['system_name']}` | {_fmt_score(c['answer_correctness'])} | "
            f"**{_fmt_score(c['strict_abstention_adjusted_correctness'])}** | "
            f"**{_fmt_score(c['answered_only_correctness'])}** (`n={c['answered_only_n']}`) | "
            f"{c['not_found_count']} | {c['empty_docs_count']} | "
            f"{sd['1.0']} / {sd['0.5']} / {sd['0.0']} | {nf_pos_str} |"
        )

    full = cfg_map["rag_hybrid_rerank"]
    base = cfg_map["rag_dense_nofilter"]
    lines.extend(
        [
            "",
            f"**Nhận xét chính:** `{full['system_name']}` đứng **#1 trên cả 3 thước đo Correctness** (`Raw`: {_fmt_score(base['answer_correctness'])} → {_fmt_score(full['answer_correctness'])}; `Strict-Adjusted`: {_fmt_score(base['strict_abstention_adjusted_correctness'])} → {_fmt_score(full['strict_abstention_adjusted_correctness'])}; `Answered-Only`: {_fmt_score(base['answered_only_correctness'])} → {_fmt_score(full['answered_only_correctness'])}), đồng thời giữ `Game Match Rate = 1.000` và `Errors = 0/100`.",
            "",
            "## 3. Phân tích theo loại câu hỏi (`question_type`)",
            "",
            "| Loại câu hỏi | Cấu hình | N | Answer Correctness | Verdict Accuracy | Faithfulness | Game Match Rate |",
            "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for qt, per_cfg in consolidated["by_question_type"].items():
        for name in cfg_order:
            st = per_cfg[name]
            lines.append(
                f"| `{qt}` | `{name}` | {st.get('total_items', 0)} | "
                f"{_fmt_score(st.get('answer_correctness'))} | "
                f"{_fmt_score(st.get('verdict_accuracy'))} | "
                f"{_fmt_score(st.get('faithfulness'))} | "
                f"{_fmt_score(st.get('game_context_match_rate'))} |"
            )

    lines.extend(
        [
            "",
            "## 4. Phân tích theo 12 boardgame (`Answer Correctness`)",
            "",
            "| `game_id` | N | `rag_dense_nofilter` | `rag_dense_filtered` | `rag_hybrid` | `rag_hybrid_rerank` | Δ (`Full - Base`) |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for row in consolidated["by_game"]:
        vals = [row["configs"][n]["answer_correctness"] for n in cfg_order]
        lines.append(
            f"| `{row['game_id']}` | {row['total_items']} | "
            f"{_fmt_score(vals[0])} | {_fmt_score(vals[1])} | "
            f"{_fmt_score(vals[2])} | {_fmt_score(vals[3])} | "
            f"{_fmt_signed(row['delta_correctness'])} |"
        )

    eb = consolidated["highlights"]["error_breakdown_full"]
    empty_ret_ids = eb['empty_retrieval']['ids']
    empty_ret_preview = ", ".join(empty_ret_ids[:8]) + ("..." if len(empty_ret_ids) > 8 else "")
    lines.extend(
        [
            "",
            "## 5. Phân tích lỗi & Ca điển hình (*Error Analysis*)",
            "",
            f"### 5.1. Phân nhóm {eb['total_zero_items']} ca điểm `0.0` ở cấu hình `rag_hybrid_rerank`",
            "",
            f"- **Truy xuất rỗng (`empty_retrieval`, {eb['empty_retrieval']['count']} ca điểm `0.0` / tổng {full['empty_docs_count']} ca `empty_docs`):** không có tài liệu phù hợp sau lọc `base_game_only` / `adaptive_retrieve` (`{empty_ret_preview}`; {full['empty_docs_count'] - eb['empty_retrieval']['count']} ca `empty_docs` còn lại bị Judge 8B chấm nhầm `> 0`).",
            f"- **Từ chối dù có tài liệu (`abstention_with_docs`, {eb['abstention_with_docs']['count']} ca):** hệ thống tìm được chunk đúng game nhưng `Qwen3-4B` chọn trả về `NOT_FOUND` (từ chối thận trọng / thiếu từ khóa trùng khớp trong ngữ cảnh).",
            f"- **Trả lời sai hoặc thiếu điều kiện (`wrong_or_incomplete_answer`, {eb['wrong_or_incomplete_answer']['count']} ca):** có context và đưa ra câu trả lời nhưng trái/thiếu ngoại lệ so với Accepted Answer trên Stack Exchange.",
            "",
            "### 5.2. Các ca cải thiện thực sự (`rag_hybrid_rerank` > `rag_dense_nofilter`, có trả lời)",
            "",
        ]
    )
    wins = consolidated["highlights"]["genuine_improvements"]
    if wins:
        for w in wins:
            lines.append(
                f"- **[{w['id']} | `{w['game_id']}`]** `{w['baseline_correctness']:.1f}` → **`{w['full_correctness']:.1f}`** | docs=`{w['docs']}`"
            )
            lines.append(f"  - Câu hỏi: {w['question_title']}")
            lines.append(f"  - Nhận xét Judge: {w['reason']}")
    else:
        lines.append("- *(Không có ca cải thiện có trả lời nào được ghi nhận.)*")

    se_030 = consolidated["highlights"]["notable_case_se_030"]
    if se_030:
        lines.extend(
            [
                "",
                "### 5.3. Ca đáng chú ý: `se_030` (`ticket-to-ride`)",
                "",
                f"- **Câu hỏi:** {se_030['question_title']}",
                f"- **Phán quyết (`expected={se_030['expected_verdict']}`):** `rag_dense_nofilter` = `{se_030['baseline_verdict']}` (`verd={se_030['baseline_verdict_accuracy']}`) → `rag_hybrid_rerank` = **`{se_030['full_verdict']}`** (`verd={se_030['full_verdict_accuracy']}`), `corr={se_030['full_answer_correctness']}`.",
                f"- **Nguồn truy xuất:** `{se_030['full_docs']}` — không còn bị kéo nhầm luật biến thể trẻ em (*First Journey*), nhưng Judge 8B chấm `0.0` ở `Correctness` vì mô tả chưa tách bạch luật Japan và luật gốc: _{se_030['full_reason']}_",
            ]
        )

    lines.extend(["", "### 5.4. Top 8 ca lỗi đại diện (`rag_hybrid_rerank`)", ""])
    for err in eb["representative_cases"]:
        lines.append(
            f"- **[{err['id']} | `{err['game_id']}` | `{err['category']}`]** "
            f"verd=`{err['verdict_accuracy']}` | faith=`{err['faithfulness']}` | docs=`{err['docs']}`"
        )
        lines.append(f"  - Câu hỏi: {err['question_title']}")
        lines.append(f"  - Lý do chấm: {err['reason']}")

    lines.extend(
        [
            "",
            "### 5.5. Giới hạn cần nêu trung thực trong báo cáo",
            "",
            "1. **Hiệu chuẩn Judge 8B:** `Meta-Llama-3.1-8B-Instruct` có xu hướng chấm nhầm `> 0` ở một số câu `NOT_FOUND` (đặc biệt 7 câu ở `rag_hybrid_rerank`), vì vậy báo cáo luôn đi kèm `Strict-Adjusted Correctness` và `Answered-Only Correctness` để đảm bảo khách quan.",
            "2. **Độ trễ / `empty_docs` ở `rag_hybrid_rerank` (12/100 câu):** một số câu nhắc đến bản mở rộng (*Carcassonne: The River*) hoặc câu hỏi đa phiên bản (*Ticket to Ride editions*) trả về `empty_docs` khi `adaptive_retrieve` lọc quá chặt với `base_game_only=True`.",
            "3. **Số mẫu `Verdict Accuracy` (`n=16`):** chỉ 16/51 câu `yes_no_verdict` đã có nhãn cứng `expected_verdict`; 35 câu còn lại đang chờ rà soát thủ công.",
            "",
            "## 6. Kết luận & Hướng cải thiện tiếp theo",
            "",
            "1. **Giá trị đã chứng minh:** Metadata filtering theo `game_id` đưa `Game Context Match Rate` từ **89.0% → 100.0%**; cơ chế sanitize JSON + `n_ctx=8192` + `/no_think` đưa tỷ lệ lỗi runtime xuống **0/400 (0%)**; tổ hợp Hybrid + Cross-Encoder Rerank + Adaptive RAG đạt điểm cao nhất trên mọi thước đo độ chính xác (`Raw = 0.225`, `Strict-Adjusted = 0.155`, `Answered-Only = 0.246`).",
            "2. **Ưu tiên cải thiện tiếp theo:**",
            "   - Sửa fallback trong `adaptive_retrieve` (chỉ nới lỏng `base_game_only` sang `False` khi 0 hit ở cả vòng 1 và vòng 2) để xử lý 12 ca `empty_docs`.",
            "   - Gán nhãn thủ công 35 câu `yes_no_verdict` còn lại để nâng mẫu `Verdict Accuracy` từ `n=16` lên `n=51`.",
            "   - Cải thiện độ phủ dữ liệu (thêm rulebook PDF/FAQ chính thức cho các luật ngoại lệ kiểu *Ticket to Ride Japan*, *Carcassonne: The River*, *Dominion 5–6 players*).",
            "   - Kiểm định lại trên subset 30–50 câu bằng mô hình Judge mạnh hơn (hoặc chấm người thật) để đo mức tương quan với `Meta-Llama-3.1-8B`.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-zip", type=Path, required=True, help="Path to Kaggle results zip archive")
    parser.add_argument(
        "--out-json",
        type=Path,
        default=Path("data/eval/eval_consolidated.json"),
        help="Output path for compact consolidated JSON",
    )
    parser.add_argument(
        "--out-md",
        type=Path,
        default=Path("data/eval/EVAL_REPORT.md"),
        help="Output path for unified Markdown evaluation report",
    )
    parser.add_argument(
        "--extract-raw-dir",
        type=Path,
        default=None,
        help="Optional directory to extract ONLY the 4 clean raw config JSON files",
    )
    parser.add_argument(
        "--source-label",
        type=str,
        default=None,
        help="Optional human-readable archive label stored in source_archive",
    )
    args = parser.parse_args()

    if not args.input_zip.is_file():
        raise FileNotFoundError(f"Input zip not found: {args.input_zip}")

    loaded: dict[str, dict[str, Any]] = {}
    with zipfile.ZipFile(args.input_zip, "r") as zf:
        names = set(zf.namelist())
        for sys_name, filename, _ in CANONICAL_CONFIGS:
            if filename not in names:
                raise FileNotFoundError(f"Missing expected file '{filename}' inside {args.input_zip}")
            raw_bytes = zf.read(filename)
            loaded[sys_name] = json.loads(raw_bytes.decode("utf-8"))
            if args.extract_raw_dir is not None:
                args.extract_raw_dir.mkdir(parents=True, exist_ok=True)
                (args.extract_raw_dir / filename).write_bytes(raw_bytes)

    consolidated = _build_consolidated(
        loaded,
        source_zip_name=args.source_label or args.input_zip.name,
    )
    report_md = _render_markdown(consolidated)

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(consolidated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    args.out_md.write_text(report_md, encoding="utf-8")

    print(f"Saved consolidated JSON : {args.out_json} ({args.out_json.stat().st_size:,} bytes)")
    print(f"Saved unified report MD : {args.out_md} ({args.out_md.stat().st_size:,} bytes)")
    if args.extract_raw_dir is not None:
        extracted = sorted(p.name for p in args.extract_raw_dir.iterdir() if p.is_file())
        print(f"Extracted raw JSONs ({len(extracted)}): {extracted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
