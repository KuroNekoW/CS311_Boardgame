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

## 5. Kết quả thực nghiệm & Ablation Study (v2)

Đã hoàn tất chạy trọn bộ **4 cấu hình × 100 câu hỏi Golden Eval** phiên bản **v2** trên **2× Tesla T4 (15 GB VRAM/GPU)** với Chatbot **`Qwen3-8B-Q4_K_M.gguf`** (`n_ctx=8192`, `limit=7`, `neighbor_window=1`, `max_chars=9_500`, `/no_think`, prompt song ngữ EN/VI, lọc citation an toàn) và Cross-Family GPU Judge **`phi-4-Q4_K_M.gguf`** (`14B`, hiệu chuẩn `NOT_FOUND=0.0` & rõ mức `0.5`), đạt **0/400 lỗi runtime** và **0/400 `empty_docs`**:

| Cấu hình | N | Raw Corr | Strict-Adj (`NOT_FOUND=0`) | Answered-Only | Verdict Acc (`n=16`) | Faithfulness | Game Match | `empty_docs` | Errors |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `rag_dense_nofilter` | 100 | `35.0%` | `35.0%` | `48.6%` (`n=72`) | `56.25%` | `85.0%` | `85.0%` | `0` | `0` |
| `rag_dense_filtered` | 100 | `33.0%` | `33.0%` | `47.8%` (`n=69`) | `56.25%` | `82.5%` | **`100.0%`** | `0` | `0` |
| **`rag_hybrid` (Best)** | **100** | **`38.0%`** | **`37.0%`** | **`52.9%` (`n=70`)** | **`56.25%`** | **`88.0%`** | **`100.0%`** | **`0`** | **`0`** |
| `rag_hybrid_rerank` | 100 | `30.0%` | `29.5%` | `46.8%` (`n=63`) | `56.25%` | `84.0%` | **`100.0%`** | `0` | `0` |

### Tiến bộ từ v1 → v2 (cấu hình tốt nhất)

| Chỉ số | v1 (`Qwen3-4B` + `Llama-3.1-8B`) | v2 (`Qwen3-8B` + `Phi-4 14B`) | Thay đổi |
| :--- | :---: | :---: | :---: |
| **Raw Answer Correctness** | `22.5%` | **`38.0%`** | **+15.5%** |
| **Strict-Adjusted (`NOT_FOUND=0`)** | `15.5%` | **`37.0%`** | **+21.5%** |
| **Answered-Only Correctness** | `24.6%` | **`52.9%`** | **+28.3%** |
| **Verdict Accuracy (`n=16`)** | `43.75%` | **`56.25%`** | **+12.5%** |
| **Faithfulness** | `54.5%` | **`88.0%`** | **+33.5%** |
| **`empty_docs`** | `12` | **`0`** | **-12** |

Xem phân tích chi tiết (bảng 12 boardgame, *Error Analysis* & lý do `rag_hybrid` vượt `rag_hybrid_rerank`) cùng minh chứng raw đầy đủ:
- **Báo cáo đầy đủ:** [`docs/EVAL_REPORT.md`](EVAL_REPORT.md)
- **Dữ liệu tổng hợp gọn (100 câu × 4 cấu hình + so sánh v1 vs v2):** [`data/eval/eval_consolidated.json`](../data/eval/eval_consolidated.json)
- **Minh chứng raw Kaggle v2 (6 file: 4 cấu hình JSON, smoke test 5 câu, `ablation_report.md` gốc):** [`data/eval/kaggle_v2_results/`](../data/eval/kaggle_v2_results/)
- **Script tổng hợp lại từ zip kết quả:** [`scripts/consolidate_eval_results.py`](../scripts/consolidate_eval_results.py)
