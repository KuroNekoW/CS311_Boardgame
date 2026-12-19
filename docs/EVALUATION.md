# Đánh giá hệ thống RAG (Evaluation & Ablation Study)

## 1. Tập dữ liệu Golden Eval (`data/eval/eval_dataset.jsonl`)

- **Số lượng:** 100 câu hỏi–đáp thực tế thu thập từ **Board & Card Games Stack Exchange** (`boardgames.stackexchange.com`) qua API v2.3 (`is_accepted = True`, `answer_score >= 6`), phủ đều trên 12 game phổ biến (`catan`, `dominion`, `carcassonne`, `pandemic`, `7wonders`, `ticket-to-ride`, `agricola`, `uno`, `bang`, `exploding-kittens`, `splendor`, `gloomhaven`).
- **Phân loại:** 51 câu `yes_no_verdict` và 49 câu `rule_explanation` (tóm tắt tại `data/eval/dataset_summary.json`).

## 2. Bộ 4 Metric đánh giá

1. **`Answer Correctness` (`0.0 / 0.5 / 1.0`)**: Độ chính xác của câu trả lời so với `ground_truth_answer` (LLM-as-a-Judge theo rubric cố định).
2. **`Verdict Accuracy` (`0.0 / 1.0`)**: Chấm cứng Exact Match nhãn phán quyết (`YES` / `NO` / `CONDITIONAL` / `NOT_FOUND`) trên nhóm `yes_no_verdict`.
3. **`Faithfulness` (`0.0`–`1.0`)**: Mức độ trung thực của câu trả lời với các chunk context truy xuất được (chống bịa luật).
4. **`Game Context Match Rate` (`0.0 / 1.0`)**: Tỷ lệ tài liệu truy xuất (`retrieved_doc_ids`) khớp đúng `game_id` của câu hỏi (phát hiện lỗi lẫn luật giữa 50 game).

## 3. Chạy kiểm thử & Sanity Check (offline, không cần Qdrant / GPU)

```powershell
.venv\Scripts\python.exe -m pytest -v
.venv\Scripts\python.exe scripts\run_eval.py --mode oracle --system-name oracle_check --judge mock
.venv\Scripts\python.exe scripts\run_eval.py --mode mock --system-name dummy_check --judge mock
.venv\Scripts\python.exe scripts\run_eval.py --compare data\eval\results_dummy_check.json data\eval\results_oracle_check.json
```

## 4. Chạy Eval & Ablation Study trên Full Hệ thống RAG

Sau khi đã chạy Qdrant (`docker compose up -d qdrant`), index chunks (`scripts/embed_chunks.py`), và có model GGUF trong `models/`:

```powershell
# 1. Dense-only, không lọc game_id, không rerank (baseline yếu)
.venv\Scripts\python.exe scripts\run_eval.py --mode rag --dense-only --no-rerank --no-game-filter --system-name rag_dense_nofilter --judge gemini

# 2. Dense-only + lọc game_id, không rerank
.venv\Scripts\python.exe scripts\run_eval.py --mode rag --dense-only --no-rerank --system-name rag_dense_filtered --judge gemini

# 3. Hybrid (Qdrant + BM25 + RRF) + lọc game_id, không rerank
.venv\Scripts\python.exe scripts\run_eval.py --mode rag --no-rerank --system-name rag_hybrid --judge gemini

# 4. Full Pipeline: Hybrid + Cross-Encoder Rerank + lọc game_id
.venv\Scripts\python.exe scripts\run_eval.py --mode rag --system-name rag_hybrid_rerank --judge gemini

# 5. Xuất bảng so sánh Ablation Study cho báo cáo
.venv\Scripts\python.exe scripts\run_eval.py --compare `
  data\eval\results_rag_dense_nofilter.json `
  data\eval\results_rag_dense_filtered.json `
  data\eval\results_rag_hybrid.json `
  data\eval\results_rag_hybrid_rerank.json
```

> **Lưu ý về `--judge`:** Hỗ trợ `--judge gemini` (cần `GEMINI_API_KEY`), `--judge openai` (cần `OPENAI_API_KEY`), `--judge local` (chạy trực tiếp bằng GGUF local không cần API ngoài), hoặc `--judge mock` để test nhanh pipeline.
