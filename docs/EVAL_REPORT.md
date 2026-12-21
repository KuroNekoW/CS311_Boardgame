# Báo cáo Tổng hợp Đánh giá & Ablation Study — CS311 BoardGame Rules RAG

## 1. Tổng quan & Thiết lập thực nghiệm

- **Tập đánh giá:** `data/eval/eval_dataset.jsonl` (**100** câu hỏi đã xác thực từ Board & Card Games Stack Exchange, phủ **12** boardgame phổ biến).
- **Phần cứng:** Kaggle 2x Tesla T4 (15 GB VRAM each) (chạy nền headless qua Kaggle Commit, 0 lỗi runtime `0/400`).
- **Chatbot (GPU 0):** `Qwen3-4B-Q4_K_M.gguf (n_ctx=8192, /no_think, JSON/citation guard)` + embedding `BAAI/bge-base-en-v1.5 (768-dim, Qdrant v1.16.3)` + reranker `BAAI/bge-reranker-base`.
- **Judge (GPU 1 — Cross-Family):** `Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf (Cross-Family GPU Judge)` (khác họ mô hình với Chatbot nhằm giảm thiên vị tự chấm *self-preference bias*, chạy 100% offline không giới hạn quota).
- **4 cấu hình Ablation Study:**
  - `rag_dense_nofilter`: Dense-only (Qdrant), không lọc `game_id`, không `base_game_only`, không rerank *(chạy xong: `2026-12-20T18:33:31.327480+00:00`)*.
  - `rag_dense_filtered`: Dense-only + lọc `game_id` + `auto_base_game`, không rerank *(chạy xong: `2026-12-20T19:13:41.656921+00:00`)*.
  - `rag_hybrid`: Hybrid (Qdrant + BM25 + RRF) + lọc `game_id` + `auto_base_game`, không rerank *(chạy xong: `2026-12-20T19:56:15.001563+00:00`)*.
  - `rag_hybrid_rerank`: Full pipeline: Hybrid + Cross-Encoder Rerank + Adaptive RAG + lọc `game_id` + `auto_base_game` *(chạy xong: `2026-12-20T20:35:48.556140+00:00`)*.

## 2. Bảng so sánh tổng hợp Ablation Study

### 2.1. Các metric chính

| Cấu hình | N | Answer Correctness | Verdict Accuracy (`n=16`) | Faithfulness | Game Match Rate | Errors |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `rag_dense_nofilter` | 100 | 0.150 (`n=100`) | 0.438 (`n=16`) | 0.475 (`n=100`) | 0.890 (`n=100`) | 0 |
| `rag_dense_filtered` | 100 | 0.130 (`n=100`) | 0.438 (`n=16`) | 0.550 (`n=100`) | 1.000 (`n=100`) | 0 |
| `rag_hybrid` | 100 | 0.115 (`n=100`) | 0.312 (`n=16`) | 0.495 (`n=100`) | 1.000 (`n=100`) | 0 |
| `rag_hybrid_rerank` | 100 | 0.225 (`n=100`) | 0.438 (`n=16`) | 0.545 (`n=88`) | 1.000 (`n=88`) | 0 |

### 2.2. Kiểm định độ nhạy & Hiệu chuẩn Judge (`Meta-Llama-3.1-8B`)

> Ghi nhận minh bạch: trên một số câu trả lời từ chối (`NOT_FOUND`), Judge 8B vẫn chấm nhầm `> 0` (chủ yếu vì suy diễn từ câu hỏi gốc thay vì chấm nghiêm ngặt câu trả lời). Để kiểm chứng kết luận xếp hạng không phụ thuộc hiện tượng này, bảng dưới đối chiếu thêm hai chỉ số khắt khe:
> - **`Strict-Adjusted Correctness`**: ép cứng `0.0` cho mọi câu `predicted_verdict == NOT_FOUND`.
> - **`Answered-Only Correctness`**: chỉ tính độ chính xác trên tập câu chatbot thực sự đưa ra câu trả lời (`predicted_verdict != NOT_FOUND`).

| Cấu hình | Raw Corr | Strict-Adjusted (`NOT_FOUND=0`) | Answered-Only Corr | `NOT_FOUND` | `empty_docs` | Phân bố điểm (`1.0 / 0.5 / 0.0`) | `NOT_FOUND` bị chấm `>0` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `rag_dense_nofilter` | 0.150 | **0.140** | **0.192** (`n=73`) | 27 | 0 | 14 / 2 / 84 | 1 (`se_010`) |
| `rag_dense_filtered` | 0.130 | **0.110** | **0.153** (`n=72`) | 28 | 0 | 12 / 2 / 86 | 2 (`se_010, se_062`) |
| `rag_hybrid` | 0.115 | **0.100** | **0.141** (`n=71`) | 29 | 0 | 10 / 3 / 87 | 2 (`se_070, se_097`) |
| `rag_hybrid_rerank` | 0.225 | **0.155** | **0.246** (`n=63`) | 37 | 12 | 22 / 1 / 77 | 7 (`se_010, se_012, se_013, se_031, se_055, se_062, se_091`) |

**Nhận xét chính:** `rag_hybrid_rerank` đứng **#1 trên cả 3 thước đo Correctness** (`Raw`: 0.150 → 0.225; `Strict-Adjusted`: 0.140 → 0.155; `Answered-Only`: 0.192 → 0.246), đồng thời giữ `Game Match Rate = 1.000` và `Errors = 0/100`.

## 3. Phân tích theo loại câu hỏi (`question_type`)

| Loại câu hỏi | Cấu hình | N | Answer Correctness | Verdict Accuracy | Faithfulness | Game Match Rate |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `rule_explanation` | `rag_dense_nofilter` | 49 | 0.112 | N/A | 0.429 | 0.878 |
| `rule_explanation` | `rag_dense_filtered` | 49 | 0.082 | N/A | 0.551 | 1.000 |
| `rule_explanation` | `rag_hybrid` | 49 | 0.082 | N/A | 0.449 | 1.000 |
| `rule_explanation` | `rag_hybrid_rerank` | 49 | 0.173 | N/A | 0.537 | 1.000 |
| `yes_no_verdict` | `rag_dense_nofilter` | 51 | 0.186 | 0.438 | 0.520 | 0.902 |
| `yes_no_verdict` | `rag_dense_filtered` | 51 | 0.176 | 0.438 | 0.549 | 1.000 |
| `yes_no_verdict` | `rag_hybrid` | 51 | 0.147 | 0.312 | 0.539 | 1.000 |
| `yes_no_verdict` | `rag_hybrid_rerank` | 51 | 0.275 | 0.438 | 0.552 | 1.000 |

## 4. Phân tích theo 12 boardgame (`Answer Correctness`)

| `game_id` | N | `rag_dense_nofilter` | `rag_dense_filtered` | `rag_hybrid` | `rag_hybrid_rerank` | Δ (`Full - Base`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `7wonders` | 10 | 0.000 | 0.000 | 0.000 | 0.100 | +0.100 |
| `agricola` | 7 | 0.143 | 0.143 | 0.214 | 0.143 | +0.000 |
| `bang` | 7 | 0.000 | 0.000 | 0.000 | 0.143 | +0.143 |
| `carcassonne` | 10 | 0.000 | 0.050 | 0.150 | 0.400 | +0.400 |
| `catan` | 10 | 0.150 | 0.150 | 0.100 | 0.200 | +0.050 |
| `dominion` | 10 | 0.200 | 0.000 | 0.000 | 0.200 | +0.000 |
| `exploding-kittens` | 7 | 0.143 | 0.143 | 0.143 | 0.214 | +0.071 |
| `gloomhaven` | 7 | 0.286 | 0.286 | 0.000 | 0.286 | +0.000 |
| `pandemic` | 10 | 0.300 | 0.200 | 0.250 | 0.300 | +0.000 |
| `splendor` | 7 | 0.429 | 0.286 | 0.429 | 0.429 | +0.000 |
| `ticket-to-ride` | 8 | 0.188 | 0.250 | 0.125 | 0.125 | -0.062 |
| `uno` | 7 | 0.000 | 0.143 | 0.000 | 0.143 | +0.143 |

## 5. Phân tích lỗi & Ca điển hình (*Error Analysis*)

### 5.1. Phân nhóm 77 ca điểm `0.0` ở cấu hình `rag_hybrid_rerank`

- **Truy xuất rỗng (`empty_retrieval`, 6 ca điểm `0.0` / tổng 12 ca `empty_docs`):** không có tài liệu phù hợp sau lọc `base_game_only` / `adaptive_retrieve` (`se_004:dominion, se_019:carcassonne, se_060:bang, se_064:catan, se_066:ticket-to-ride, se_092:pandemic`; 6 ca `empty_docs` còn lại bị Judge 8B chấm nhầm `> 0`).
- **Từ chối dù có tài liệu (`abstention_with_docs`, 24 ca):** hệ thống tìm được chunk đúng game nhưng `Qwen3-4B` chọn trả về `NOT_FOUND` (từ chối thận trọng / thiếu từ khóa trùng khớp trong ngữ cảnh).
- **Trả lời sai hoặc thiếu điều kiện (`wrong_or_incomplete_answer`, 47 ca):** có context và đưa ra câu trả lời nhưng trái/thiếu ngoại lệ so với Accepted Answer trên Stack Exchange.

### 5.2. Các ca cải thiện thực sự (`rag_hybrid_rerank` > `rag_dense_nofilter`, có trả lời)

- **[se_009 | `dominion`]** `0.0` → **`1.0`** | docs=`['dominion__hinterlands-card-descriptions', 'dominion__intrigue-card-descriptions', 'dominion__cornucopia-card-descriptions', 'dominion__guilds-card-descriptions', 'dominion__villages-vs-silver']`
  - Câu hỏi: Can you use Throne Room to Mine a Copper to a Gold?
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling and key rule conditions of the reference, correctly explaining that using Throne Room on Mine allows trashing one copper to gain a gold.
- **[se_011 | `catan`]** `0.0` → **`1.0`** | docs=`['catan__faq', 'catan__land-ho', 'catan__glossary']`
  - Câu hỏi: Can a settlement disrupt roads in Settlers of Catan
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling and key rule conditions of the reference, stating that a settlement can disrupt an existing road and clarifying the consequences of a broken road.
- **[se_035 | `uno`]** `0.0` → **`1.0`** | docs=`['uno__game-rules', 'uno__cards', 'uno__index']`
  - Câu hỏi: Didn't Say Uno Before Running Out of Cards
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling/conclusion and key rule conditions of the reference, correctly stating that the hand is over and Player 2 has already won, and that Player 1 cannot call them out a...
- **[se_072 | `bang`]** `0.0` → **`1.0`** | docs=`['bang__game-rules', 'bang__cards', 'bang__the-characters']`
  - Câu hỏi: Distance between characters
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling and key rule conditions of the reference, correctly stating that an eliminated player no longer contributes to distance and that some players will get 'closer' whe...
- **[se_074 | `splendor`]** `0.0` → **`1.0`** | docs=`['splendor__index', 'splendor__game-rules']`
  - Câu hỏi: If I have 10 gems, can I still reserve a card?
  - Nhận xét Judge: The chatbot answer accurately matches the core ruling and key rule conditions of the reference, correctly stating that having 10 gems at the beginning of the turn allows reserving a card and that the rule allows havin...
- **[se_090 | `ticket-to-ride`]** `0.0` → **`1.0`** | docs=`['ticket-to-ride__europe', 'ticket-to-ride__ussr', 'ticket-to-ride__nordic-countries']`
  - Câu hỏi: Does everyone get to see the color of a train card drawn from the pile?
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling that players do not have to show the color of the train cards drawn from the pile, and correctly cites the specific rule conditions that support this conclusion.
- **[se_099 | `gloomhaven`]** `0.0` → **`1.0`** | docs=`['gloomhaven__game-rules', 'gloomhaven__faq', 'gloomhaven__playing-a-campaign']`
  - Câu hỏi: Is chest loot in "real gold" or "gold tokens"?
  - Nhận xét Judge: The Chatbot Answer accurately matches the core ruling and key rule conditions of the reference, correctly stating that the '10 gold' from looting a chest is converted into gold tokens, which are then multiplied based...
- **[se_061 | `exploding-kittens`]** `0.0` → **`0.5`** | docs=`['exploding-kittens__index', 'exploding-kittens__game-rules', 'exploding-kittens__special-combos']`
  - Câu hỏi: What happens to exploded kittens?
  - Nhận xét Judge: The Chatbot Answer correctly identifies the initial action when a player is eliminated by an exploding kitten, but fails to address the specific question of what happens to the kitten in the discard pile, which is not...

### 5.3. Ca đáng chú ý: `se_030` (`ticket-to-ride`)

- **Câu hỏi:** Do you LOSE points for uncompleted destination tickets in Ticket to Ride Japan?
- **Phán quyết (`expected=YES`):** `rag_dense_nofilter` = `None` (`verd=0.0`) → `rag_hybrid_rerank` = **`YES`** (`verd=1.0`), `corr=0.0`.
- **Nguồn truy xuất:** `['ticket-to-ride__index', 'ticket-to-ride__game-rules', 'ticket-to-ride__nordic-countries']` — không còn bị kéo nhầm luật biến thể trẻ em (*First Journey*), nhưng Judge 8B chấm `0.0` ở `Correctness` vì mô tả chưa tách bạch luật Japan và luật gốc: _The Chatbot Answer contradicts the Verified Reference Answer by stating that the base game rules apply to Japan, which is not explicitly mentioned in the Japan instructions and contradicts the implication that the Japan instructions override the base game r..._

### 5.4. Top 8 ca lỗi đại diện (`rag_hybrid_rerank`)

- **[se_002 | `carcassonne` | `wrong_or_incomplete_answer`]** verd=`None` | faith=`1.0` | docs=`['carcassonne__index', 'carcassonne__game-rules']`
  - Câu hỏi: There seem to be several different scoring systems for fields/cities in Carcassonne -- which is correct?
  - Lý do chấm: The Chatbot Answer incorrectly states that cities score 2 points per tile used, plus 2 bonus points for each shield or banner, and that fields only score in the final round when adjacent to completed cities, which contradicts the reference.
- **[se_003 | `7wonders` | `wrong_or_incomplete_answer`]** verd=`None` | faith=`1.0` | docs=`['7wonders__game-rules']`
  - Câu hỏi: Can a resource card be used more than once in a turn when allowed to build more than one structure?
  - Lý do chấm: The Chatbot Answer contradicts the reference, as it states the player cannot use the Mine to pay for both structures, but the reference suggests treating the 2nd wonder's power as a separate turn, allowing the player to use resources onc...
- **[se_006 | `catan` | `wrong_or_incomplete_answer`]** verd=`None` | faith=`1.0` | docs=`['catan__the-wonders-of-catan', 'catan__faq', 'catan__game-rules', 'catan__glossary', 'catan__cloth-for-catan']`
  - Câu hỏi: Does a player win Catan if they forget to count their points?
  - Lý do chấm: The Chatbot Answer incorrectly states that player A has no grounds to be considered a winner, when in fact the rules state that the game ends as soon as a player reaches 10 victory points on their turn, and the first player to achieve th...
- **[se_007 | `carcassonne` | `wrong_or_incomplete_answer`]** verd=`None` | faith=`0.0` | docs=`['carcassonne__index', 'carcassonne__game-rules']`
  - Câu hỏi: Is it possible to have an unplayable tile?
  - Lý do chấm: The chatbot answer contradicts the reference by stating it's not possible to have an unplayable tile, whereas the reference explicitly states a scenario where a drawn tile has no legal placement.
- **[se_005 | `pandemic` | `abstention_with_docs`]** verd=`None` | faith=`0.0` | docs=`['pandemic__index']`
  - Câu hỏi: Why is the Pandemic starting position always Atlanta?
  - Lý do chấm: The Chatbot Answer fails to provide a valid reason for the starting position being Atlanta, whereas the Verified Reference Answer provides a clear explanation based on the game's theme and the role of the CDC.
- **[se_008 | `7wonders` | `abstention_with_docs`]** verd=`None` | faith=`0.0` | docs=`['7wonders__index', '7wonders__game-rules']`
  - Câu hỏi: In Seven Wonders can you use the "Play card from Discard Piles" ability to play an age III card?
  - Lý do chấm: The Chatbot Answer contradicts the Verified Reference Answer, which states that when playing the wonder on the last turn, you have access to all cards previously discarded, including those from Age III.
- **[se_004 | `dominion` | `empty_retrieval`]** verd=`None` | faith=`None` | docs=`[]`
  - Câu hỏi: Setup for more than 4 players in Dominion?
  - Lý do chấm: The Chatbot Answer does not provide any information about the setup for 5-6 players in Dominion, contradicting the Verified Reference Answer which outlines specific rules for this scenario.
- **[se_019 | `carcassonne` | `empty_retrieval`]** verd=`None` | faith=`None` | docs=`[]`
  - Câu hỏi: What expansions for Carcassonne add variety without changing the character too much?
  - Lý do chấm: The Chatbot Answer does not provide any information about Carcassonne expansions, contradicting the Verified Reference Answer which lists several expansions that add variety without changing the character of the game.

### 5.5. Giới hạn cần nêu trung thực trong báo cáo

1. **Hiệu chuẩn Judge 8B:** `Meta-Llama-3.1-8B-Instruct` có xu hướng chấm nhầm `> 0` ở một số câu `NOT_FOUND` (đặc biệt 7 câu ở `rag_hybrid_rerank`), vì vậy báo cáo luôn đi kèm `Strict-Adjusted Correctness` và `Answered-Only Correctness` để đảm bảo khách quan.
2. **Độ trễ / `empty_docs` ở `rag_hybrid_rerank` (12/100 câu):** một số câu nhắc đến bản mở rộng (*Carcassonne: The River*) hoặc câu hỏi đa phiên bản (*Ticket to Ride editions*) trả về `empty_docs` khi `adaptive_retrieve` lọc quá chặt với `base_game_only=True`.
3. **Số mẫu `Verdict Accuracy` (`n=16`):** chỉ 16/51 câu `yes_no_verdict` đã có nhãn cứng `expected_verdict`; 35 câu còn lại đang chờ rà soát thủ công.

## 6. Kết luận & Hướng cải thiện tiếp theo

1. **Giá trị đã chứng minh:** Metadata filtering theo `game_id` đưa `Game Context Match Rate` từ **89.0% → 100.0%**; cơ chế sanitize JSON + `n_ctx=8192` + `/no_think` đưa tỷ lệ lỗi runtime xuống **0/400 (0%)**; tổ hợp Hybrid + Cross-Encoder Rerank + Adaptive RAG đạt điểm cao nhất trên mọi thước đo độ chính xác (`Raw = 0.225`, `Strict-Adjusted = 0.155`, `Answered-Only = 0.246`).
2. **Ưu tiên cải thiện tiếp theo:**
   - Sửa fallback trong `adaptive_retrieve` (chỉ nới lỏng `base_game_only` sang `False` khi 0 hit ở cả vòng 1 và vòng 2) để xử lý 12 ca `empty_docs`.
   - Gán nhãn thủ công 35 câu `yes_no_verdict` còn lại để nâng mẫu `Verdict Accuracy` từ `n=16` lên `n=51`.
   - Cải thiện độ phủ dữ liệu (thêm rulebook PDF/FAQ chính thức cho các luật ngoại lệ kiểu *Ticket to Ride Japan*, *Carcassonne: The River*, *Dominion 5–6 players*).
   - Kiểm định lại trên subset 30–50 câu bằng mô hình Judge mạnh hơn (hoặc chấm người thật) để đo mức tương quan với `Meta-Llama-3.1-8B`.
