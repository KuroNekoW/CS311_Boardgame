# Báo cáo Tổng hợp Đánh giá & Ablation Study (v2) — CS311 BoardGame Rules RAG

## 1. Tổng quan & Thiết lập thực nghiệm

- **Tập đánh giá:** `data/eval/eval_dataset.jsonl` (**100** câu hỏi đã xác thực từ Board & Card Games Stack Exchange, phủ **12** boardgame phổ biến).
- **Phần cứng:** Kaggle 2x Tesla T4 (15 GB VRAM each) (chạy nền headless qua Kaggle Commit, **0 lỗi runtime `0/400`**).
- **Chatbot (GPU 0):** `Qwen3-8B-Q4_K_M.gguf (n_ctx=8192, /no_think, EN/VI prompts, citation guard)` + embedding `BAAI/bge-base-en-v1.5 (768-dim, Qdrant v1.16.3)` + reranker `BAAI/bge-reranker-base (max_length=512)`.
- **Judge (GPU 1 — Cross-Family):** `phi-4-Q4_K_M.gguf (Cross-Family GPU Judge, calibrated rubric)` (khác họ mô hình với Chatbot nhằm giảm thiên vị tự chấm *self-preference bias*, chạy 100% offline không giới hạn quota).
- **Cấu hình truy hồi & ngữ cảnh v2:** `limit=7`, `max_chars=9_500`, `neighbor_window=1`, `n_ctx=8192`, `max_output_tokens=1024`, fixed `adaptive_retrieve`.
- **Minh chứng raw Kaggle v2:** [`data/eval/kaggle_v2_results`](../data/eval/kaggle_v2_results) (đầy đủ 4 file `results_rag_*.json`, `results_rag_smoke_5.json`, và `ablation_report.md` gốc từ Kaggle).
- **4 cấu hình Ablation Study:**
  - `rag_dense_nofilter`: Dense-only (Qdrant), không lọc `game_id`, không `base_game_only`, không rerank *(chạy xong: `2026-12-27T13:46:40.197980+00:00`)*.
  - `rag_dense_filtered`: Dense-only + lọc `game_id` + `auto_base_game`, không rerank *(chạy xong: `2026-12-27T14:30:53.246453+00:00`)*.
  - `rag_hybrid`: Hybrid (Qdrant + BM25 + RRF) + lọc `game_id` + `auto_base_game`, không rerank *(chạy xong: `2026-12-27T15:16:20.334452+00:00`)*.
  - `rag_hybrid_rerank`: Full pipeline: Hybrid + Cross-Encoder Rerank + Adaptive RAG + lọc `game_id` + `auto_base_game` *(chạy xong: `2026-12-27T16:01:46.389723+00:00`)*.

## 2. Bảng so sánh tổng hợp Ablation Study (v2)

### 2.1. Các metric chính

| Cấu hình | N | Answer Correctness | Strict-Adj (`NOT_FOUND=0`) | Answered-Only | Verdict Acc (`n=16`) | Faithfulness | Game Match | `empty_docs` | Errors |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `rag_dense_nofilter` | 100 | 35.0% | 35.0% | 48.6% (`n=72`) | 56.25% | 85.0% | 85.0% | 0 | 0 |
| `rag_dense_filtered` | 100 | 33.0% | 33.0% | 47.8% (`n=69`) | 56.25% | 82.5% | 100.0% | 0 | 0 |
| **`rag_hybrid`** | 100 | **38.0%** | **37.0%** | **52.9%** (`n=70`) | 56.25% | 88.0% | 100.0% | 0 | 0 |
| `rag_hybrid_rerank` | 100 | 30.0% | 29.5% | 46.8% (`n=63`) | 56.25% | 84.0% | 100.0% | 0 | 0 |

### 2.2. Hiệu chuẩn Judge & Phân bố điểm

| Cấu hình | Phân bố (`1.0 / 0.5 / 0.0`) | `NOT_FOUND` | `NOT_FOUND` bị chấm `>0` | `empty_docs` | `GameMatch n` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `rag_dense_nofilter` | 28 / 14 / 58 | 28 | 0 | 0 | 100 |
| `rag_dense_filtered` | 25 / 16 / 59 | 31 | 0 | 0 | 100 |
| `rag_hybrid` | 31 / 14 / 55 | 30 | 2 (`se_065, se_079`) | 0 | 100 |
| `rag_hybrid_rerank` | 25 / 10 / 65 | 37 | 1 (`se_075`) | 0 | 100 |

**Kết luận nổi bật:** `rag_hybrid` đạt **#1 trên toàn bộ các chỉ số**: `Raw = 38.0%`, `Strict-Adjusted = 37.0%`, `Answered-Only = 52.9%` (`n=70`), `Verdict Accuracy = 56.25%`, `Faithfulness = 88.0%`, `Game Match = 100.0%` (`n=100`), `empty_docs = 0`, `Errors = 0`.

## 3. So sánh tiến bộ: v1 vs v2 (cấu hình tốt nhất)

| Chỉ số | v1 (`rag_hybrid_rerank` — `Qwen3-4B-Q4_K_M.gguf (n_ctx=8192, /no_think, JSON/citation guard)` + `Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf (Cross-Family GPU Judge)`) | v2 (`rag_hybrid` — `Qwen3-8B-Q4_K_M.gguf (n_ctx=8192, /no_think, EN/VI prompts, citation guard)` + `phi-4-Q4_K_M.gguf (Cross-Family GPU Judge, calibrated rubric)`) | Thay đổi |
| :--- | :---: | :---: | :---: |
| **Raw Answer Correctness** | 22.5% | **38.0%** | **+15.5%** |
| **Strict-Adjusted (`NOT_FOUND=0`)** | 15.5% | **37.0%** | **+21.5%** |
| **Answered-Only Correctness** | 24.6% | **52.9%** | **+28.3%** |
| **Verdict Accuracy (`n=16`)** | 43.75% | **56.25%** | **+12.5%** |
| **Faithfulness** | 54.5% | **88.0%** | **+33.5%** |
| **Game Context Match Rate** | 100.0% | **100.0%** | **+0.0%** |
| **`empty_docs`** | 12 | **0** | **-12** |
| **Lỗi runtime (`Errors`)** | 0 | **0** | Ổn định 100% |

## 4. Phân tích theo loại câu hỏi (`question_type`)

| Loại câu hỏi | Cấu hình | N | Answer Correctness | Verdict Accuracy | Faithfulness | Game Match Rate |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `rule_explanation` | `rag_dense_nofilter` | 49 | 0.316 | N/A | 0.796 | 0.857 |
| `rule_explanation` | `rag_dense_filtered` | 49 | 0.255 | N/A | 0.827 | 1.000 |
| `rule_explanation` | `rag_hybrid` | 49 | 0.286 | N/A | 0.878 | 1.000 |
| `rule_explanation` | `rag_hybrid_rerank` | 49 | 0.235 | N/A | 0.837 | 1.000 |
| `yes_no_verdict` | `rag_dense_nofilter` | 51 | 0.382 | 0.562 | 0.902 | 0.843 |
| `yes_no_verdict` | `rag_dense_filtered` | 51 | 0.402 | 0.562 | 0.824 | 1.000 |
| `yes_no_verdict` | `rag_hybrid` | 51 | 0.471 | 0.562 | 0.882 | 1.000 |
| `yes_no_verdict` | `rag_hybrid_rerank` | 51 | 0.363 | 0.562 | 0.843 | 1.000 |

## 5. Phân tích theo 12 boardgame (`Answer Correctness`)

| `game_id` | N | `rag_dense_nofilter` | `rag_dense_filtered` | `rag_hybrid` | `rag_hybrid_rerank` | Δ (`rag_hybrid - Base`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `7wonders` | 10 | 0.100 | 0.100 | 0.100 | 0.050 | +0.000 |
| `agricola` | 7 | 0.357 | 0.286 | 0.286 | 0.286 | -0.071 |
| `bang` | 7 | 0.214 | 0.357 | 0.357 | 0.500 | +0.143 |
| `carcassonne` | 10 | 0.050 | 0.250 | 0.300 | 0.250 | +0.250 |
| `catan` | 10 | 0.650 | 0.650 | 0.650 | 0.450 | +0.000 |
| `dominion` | 10 | 0.400 | 0.250 | 0.300 | 0.100 | -0.100 |
| `exploding-kittens` | 7 | 0.214 | 0.286 | 0.286 | 0.286 | +0.071 |
| `gloomhaven` | 7 | 0.357 | 0.357 | 0.429 | 0.357 | +0.071 |
| `pandemic` | 10 | 0.450 | 0.350 | 0.350 | 0.350 | -0.100 |
| `splendor` | 7 | 0.857 | 0.643 | 0.786 | 0.571 | -0.071 |
| `ticket-to-ride` | 8 | 0.250 | 0.188 | 0.312 | 0.125 | +0.062 |
| `uno` | 7 | 0.357 | 0.286 | 0.500 | 0.429 | +0.143 |

## 6. Phân tích lỗi & Phát hiện kỹ thuật (*Error Analysis*)

### 6.1. Vì sao `rag_hybrid` (38.0%) vượt `rag_hybrid_rerank` (30.0%) trong v2?

- Đối chiếu từng câu: `rag_hybrid` thắng **16** câu, `rag_hybrid_rerank` thắng **5** câu; trong đó **7/16** ca tụt điểm xảy ra khi `rag_hybrid_rerank` chuyển sang `NOT_FOUND`.
- **Nguyên nhân 1 — Nới lỏng `base_game_only=False` khi `is_low_rerank`:** trong lần chạy v2 trên Kaggle, nhánh `is_low_rerank` cho phép kéo thêm tài liệu biến thể/mở rộng (ví dụ `catan__two-players`, `catan__throught-the-desert`) chen lên top kết quả làm nhiễu câu hỏi luật gốc. Trong bản sửa `src/boardgame_rag/retrieval/adaptive.py` đưa lên repo, hệ thống **chỉ nới lỏng `base_game_only` khi `is_empty`** (hoặc fallback cuối) để tránh ô nhiễm luật.
- **Nguyên nhân 2 — Giới hạn 512 token của `BAAI/bge-reranker-base`:** khi câu hỏi Stack Exchange dài (~150–300 token) ghép với chunk `480` token, cross-encoder cắt cụt phần cuối của chunk nên xếp hạng kém hơn so với việc `Qwen3-8B` đọc trực tiếp top-7 chunk + neighbor (`9.500` ký tự) từ `rag_hybrid`.

### 6.2. Phân nhóm 55 ca điểm `0.0` ở cấu hình `rag_hybrid`

- **Truy xuất rỗng (`empty_retrieval`, 0 ca):** không còn câu nào bị rỗng tài liệu.
- **Từ chối dù có tài liệu (`abstention_with_docs`, 28 ca):** tìm được tài liệu đúng game nhưng mô hình thận trọng chọn `NOT_FOUND` khi nguồn tóm tắt thiếu chi tiết ngoại lệ.
- **Trả lời sai hoặc thiếu điều kiện (`wrong_or_incomplete_answer`, 27 ca):** có context nhưng diễn giải sai hoặc thiếu điều kiện phụ so với Accepted Answer trên Stack Exchange.

### 6.3. Các ca cải thiện thực sự (`rag_hybrid` > `rag_dense_nofilter`, có trả lời)

- **[se_007 | `carcassonne`]** `0.0` → **`1.0`** | docs=`['carcassonne__game-rules', 'carcassonne__index']`
  - Câu hỏi: Is it possible to have an unplayable tile?
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling and key rule conditions of the Verified Reference Answer, including the scenario and the action to be taken.
- **[se_018 | `ticket-to-ride`]** `0.0` → **`1.0`** | docs=`['ticket-to-ride__europe', 'ticket-to-ride__canada', 'ticket-to-ride__game-rules', 'ticket-to-ride__index', 'ticket-to-ride__germany']`
  - Câu hỏi: Is the "Longest Route" in Ticket to Ride determined by train cars or cities?
  - Nhận xét Judge: The Chatbot Answer correctly states that the 'Longest Route' is determined by the number of train cars in the route, matching the core ruling of the Verified Reference Answer.
- **[se_035 | `uno`]** `0.0` → **`1.0`** | docs=`['uno__game-rules', 'uno__index', 'uno__cards']`
  - Câu hỏi: Didn't Say Uno Before Running Out of Cards
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling of the Verified Reference Answer, stating that once a player has no cards left, the hand is over, and Player 1 cannot call out Player 2 after the hand has ended.
- **[se_039 | `gloomhaven`]** `0.0` → **`1.0`** | docs=`['gloomhaven__faq', 'gloomhaven__game-rules']`
  - Câu hỏi: Does it count as me landing the killing blow if a monster dies to a Wound that I inflicted?
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling from the Verified Reference Answer, stating that no credit is given for a monster dying from a Wound inflicted by the player.
- **[se_050 | `splendor`]** `0.0` → **`1.0`** | docs=`['splendor__game-rules', 'splendor__index']`
  - Câu hỏi: Can you take 2 gems of the same kind for 2-3 players?
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling and key rule conditions of the Verified Reference Answer, correctly explaining the rule about taking 2 gems of the same kind.
- **[se_072 | `bang`]** `0.0` → **`1.0`** | docs=`['bang__game-rules', 'bang__cards', 'bang__index']`
  - Câu hỏi: Distance between characters
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling and key rule conditions of the Verified Reference Answer, confirming that the distance between characters decreases when a player is eliminated.
- **[se_073 | `exploding-kittens`]** `0.0` → **`1.0`** | docs=`['exploding-kittens__game-rules', 'exploding-kittens__index', 'exploding-kittens__special-combos']`
  - Câu hỏi: Playing pairs of non-cat cards
  - Nhận xét Judge: The Chatbot Answer accurately reflects the core ruling from the Verified Reference Answer, acknowledging that playing pairs of cards with instructions is allowed under the advanced rules.
- **[se_003 | `7wonders`]** `0.0` → **`0.5`** | docs=`['7wonders__game-rules']`
  - Câu hỏi: Can a resource card be used more than once in a turn when allowed to build more than one structure?
  - Nhận xét Judge: The Chatbot Answer correctly identifies that the player can play both cards due to the 2nd wonder's effect, but it does not mention the consensus opinion that treats Babylon's power as a separate turn, which is a key...

### 6.4. Top 8 ca lỗi đại diện (`rag_hybrid`)

- **[se_002 | `carcassonne` | `wrong_or_incomplete_answer`]** verd=`None` | faith=`1.0` | docs=`['carcassonne__game-rules', 'carcassonne__index']`
  - Câu hỏi: There seem to be several different scoring systems for fields/cities in Carcassonne -- which is correct?
  - Lý do chấm: The Chatbot Answer does not address the differences in scoring systems across editions or the specific changes from 1st to 3rd edition, which are crucial to the Verified Reference Answer.
- **[se_006 | `catan` | `wrong_or_incomplete_answer`]** verd=`None` | faith=`1.0` | docs=`['catan__faq', 'catan__game-rules', 'catan__glossary', 'catan__the-forgotten-tribe', 'catan__cloth-for-catan']`
  - Câu hỏi: Does a player win Catan if they forget to count their points?
  - Lý do chấm: The Chatbot Answer contradicts the Verified Reference Answer by stating player B is the rightful winner, whereas the reference clearly states player A is the winner.
- **[se_008 | `7wonders` | `wrong_or_incomplete_answer`]** verd=`None` | faith=`0.5` | docs=`['7wonders__game-rules', '7wonders__index']`
  - Câu hỏi: In Seven Wonders can you use the "Play card from Discard Piles" ability to play an age III card?
  - Lý do chấm: The Chatbot Answer abstains from providing a concrete ruling, whereas the Verified Reference Answer clearly states that you can access Age III cards discarded in the last turn.
- **[se_009 | `dominion` | `wrong_or_incomplete_answer`]** verd=`0.0` | faith=`1.0` | docs=`['dominion__intrigue-card-descriptions', 'dominion__seaside-card-descriptions', 'dominion__hinterlands-card-descriptions', 'dominion__cornucopia-card-descriptions', 'dominion__prosperity-card-descriptions', 'dominion__adventures-card-descriptions']`
  - Câu hỏi: Can you use Throne Room to Mine a Copper to a Gold?
  - Lý do chấm: The Chatbot Answer abstains from providing a concrete ruling, whereas the Verified Reference Answer clearly states that it is legal to gain a Gold from a Copper using Throne Room-ed Mine.
- **[se_005 | `pandemic` | `abstention_with_docs`]** verd=`None` | faith=`1.0` | docs=`['pandemic__index', 'pandemic__game-rules']`
  - Câu hỏi: Why is the Pandemic starting position always Atlanta?
  - Lý do chấm: The Chatbot Answer contradicts the Verified Reference Answer by stating that the reasoning is not specified, whereas the reference explicitly states the reason is the CDC's location in Atlanta.
- **[se_013 | `7wonders` | `abstention_with_docs`]** verd=`None` | faith=`1.0` | docs=`['7wonders__wonder-pack', '7wonders__cities', '7wonders__index']`
  - Câu hỏi: What to do when all 3 diplomacy tokens are in use and you need a 4th?
  - Lý do chấm: The Chatbot Answer abstains from providing a concrete ruling, whereas the Verified Reference Answer suggests using a stand-in token in such scenarios.

## 7. Kết luận & Hướng cải thiện tiếp theo

1. **Giá trị đã chứng minh:** Sửa `adaptive_retrieve` đưa `empty_docs` từ **12 → 0** trong khi giữ `Game Match Rate = 100.0%` trên đủ **100/100** câu; nâng `Qwen3-8B` + mở rộng ngữ cảnh (`limit=7`, `neighbor_window=1`, `max_chars=9.500`) + hiệu chuẩn prompt/Judge đẩy `Raw Correctness` lên **`38.0%`**, `Answered-Only` lên **`52.9%`**, `Verdict Accuracy` lên **`56.25%`**, và `Faithfulness` lên **`88.0%`**.
2. **Ưu tiên cải thiện tiếp theo:**
   - Gán nhãn thủ công 35 câu `yes_no_verdict` còn lại để nâng mẫu `Verdict Accuracy` từ `n=16` lên `n=51`.
   - Cải thiện độ phủ dữ liệu (thêm rulebook PDF/FAQ chính thức cho các luật ngoại lệ kiểu *7 Wonders*, *Ticket to Ride Japan*, *Carcassonne: The River*).
   - Thử nghiệm reranker hỗ trợ context dài (ví dụ `bge-reranker-v2-m3`) hoặc chunk nhỏ hơn (256–320 token) để khai thác trọn vẹn tiềm năng Cross-Encoder.
