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

## 5. Kết quả thực nghiệm & Ablation Study (Kaggle GPU)

Đã hoàn tất chạy nền trọn bộ **4 cấu hình × 100 câu hỏi Golden Eval** trên **Kaggle 2× Tesla T4** với Cross-Family Local GPU Judge **`Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf`** (GPU 1) chấm cho Chatbot **`Qwen3-4B-Q4_K_M.gguf`** (GPU 0, `n_ctx=8192`, `/no_think`, JSON/citation sanitization), đạt **0/400 lỗi runtime**:

| Cấu hình | Raw Corr | Strict-Adj (`NOT_FOUND=0`) | Answered-Only Corr | Verdict Acc (`n=16`) | Faithfulness | Game Match | Errors |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `rag_dense_nofilter` | `0.150` | `0.140` | `0.192` (`n=73`) | `0.438` | `0.475` | `0.890` | `0` |
| `rag_dense_filtered` | `0.130` | `0.110` | `0.153` (`n=72`) | `0.438` | **`0.550`** | **`1.000`** | `0` |
| `rag_hybrid` | `0.115` | `0.100` | `0.141` (`n=71`) | `0.312` | `0.495` | **`1.000`** | `0` |
| **`rag_hybrid_rerank`** | **`0.225`** | **`0.155`** | **`0.246`** (`n=63`) | `0.438` | `0.545` (`n=88`) | **`1.000`** (`n=88`) | **`0`** |

Xem phân tích chi tiết (hiệu chuẩn Judge, phân tích theo `question_type`, bảng 12 boardgame, *Error Analysis* & hướng cải thiện) và tài nguyên tái lập:
- **Báo cáo đầy đủ:** [`docs/EVAL_REPORT.md`](EVAL_REPORT.md)
- **Dữ liệu tổng hợp gọn (100 câu × 4 cấu hình):** [`data/eval/eval_consolidated.json`](../data/eval/eval_consolidated.json)
- **Script tổng hợp lại từ zip kết quả:** [`scripts/consolidate_eval_results.py`](../scripts/consolidate_eval_results.py)
- **Notebook chạy lại trên Kaggle GPU (0 API key / 0 quota):** [`notebooks/CS311_Boardgame_RAG_Eval_Kaggle.ipynb`](../notebooks/CS311_Boardgame_RAG_Eval_Kaggle.ipynb) (hướng dẫn: [`notebooks/README_KAGGLE.md`](../notebooks/README_KAGGLE.md))
