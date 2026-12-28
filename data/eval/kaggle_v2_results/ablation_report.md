# Kết quả Eval & Ablation Study (v2) — CS311 BoardGame Rules RAG

- **Chatbot model:** `Qwen3-8B-Q4_K_M.gguf` (`n_ctx=8192`, `/no_think`, `ANSWER_SYSTEM_PROMPT_EN`)
- **Judge mode:** `local_judge (phi-4-Q4_K_M.gguf — Cross-Family GPU Judge)` (calibrated rubric: `NOT_FOUND=0.0`, clear `0.5`)
- **Retrieval & Context:** `limit=7`, `max_chars=9500`, `neighbor_window=1`, fixed `adaptive_retrieve`
- **Eval limit:** `100`

## Bảng so sánh tổng hợp (v2)

| Cấu hình | N | Raw Corr | Strict-Adj | Answered-Only | Verdict Acc | Faithfulness | Game Match | `empty_docs` | `vi_leaks` | Errors |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `rag_dense_nofilter` | 100 | 0.350 | 0.350 | 0.486 (`n=72`) | 0.562 | 0.850 | 0.850 | 0 | 0 | 0 |
| `rag_dense_filtered` | 100 | 0.330 | 0.330 | 0.478 (`n=69`) | 0.562 | 0.825 | 1.000 | 0 | 1 | 0 |
| `rag_hybrid` | 100 | 0.380 | 0.370 | 0.529 (`n=70`) | 0.562 | 0.880 | 1.000 | 0 | 1 | 0 |
| `rag_hybrid_rerank` | 100 | 0.300 | 0.295 | 0.468 (`n=63`) | 0.562 | 0.840 | 1.000 | 0 | 1 | 0 |

## Error Analysis — Top 8 ca điểm thấp nhất (`rag_hybrid_rerank`)

- **[se_009 | `dominion`]** corr=`0.0` | verd=`0.0` | faith=`1.0` | docs=`['dominion__hinterlands-card-descriptions', 'dominion__intrigue-card-descriptions', 'dominion__cornucopia-card-descriptions', 'dominion__guilds-card-descriptions', 'dominion__villages-vs-silver', 'dominion__adventures-card-descriptions']`
  - Câu hỏi: Can you use Throne Room to Mine a Copper to a Gold?
  - Lý do chấm: The Chatbot Answer abstains from providing a concrete ruling, whereas the Verified Reference Answer clearly states that it is legal to trash Copper -> Silver -> Gold using Throne Room-ed Mine.
- **[se_020 | `pandemic`]** corr=`0.0` | verd=`0.0` | faith=`0.0` | docs=`['pandemic__game-rules', 'pandemic__index']`
  - Câu hỏi: In Pandemic, do certain setup and card order combinations make it impossible to win?
  - Lý do chấm: The Chatbot Answer abstains from providing a concrete ruling, whereas the Verified Reference Answer confirms that certain setups can make it impossible to win.
- **[se_025 | `exploding-kittens`]** corr=`0.0` | verd=`0.0` | faith=`0.0` | docs=`['exploding-kittens__game-rules', 'exploding-kittens__index']`
  - Câu hỏi: Can I Nope a Defuse?
  - Lý do chấm: The Chatbot Answer incorrectly states that a Nope card can negate a Defuse card, directly contradicting the Verified Reference Answer.
- **[se_078 | `ticket-to-ride`]** corr=`0.0` | verd=`0.0` | faith=`1.0` | docs=`['ticket-to-ride__index', 'ticket-to-ride__game-rules', 'ticket-to-ride__ussr', 'ticket-to-ride__europe', 'ticket-to-ride__nordic-countries']`
  - Câu hỏi: At the end of the game, can you play a route that is longer than your number of trains?
  - Lý do chấm: The Chatbot Answer abstains from giving a concrete ruling, while the Verified Reference Answer clearly states you are limited by the number of trains you started with.
- **[se_084 | `bang`]** corr=`0.0` | verd=`0.0` | faith=`1.0` | docs=`['bang__index', 'bang__cards', 'bang__the-characters', 'bang__game-rules']`
  - Câu hỏi: Can You Shoot Yourself in Bang?
  - Lý do chấm: The Chatbot Answer abstains from providing a concrete ruling, whereas the Verified Reference Answer specifies that a player can get themselves shot by playing a Duel and not responding.
- **[se_090 | `ticket-to-ride`]** corr=`0.0` | verd=`0.0` | faith=`1.0` | docs=`['ticket-to-ride__europe', 'ticket-to-ride__ussr', 'ticket-to-ride__nordic-countries', 'ticket-to-ride__germany']`
  - Câu hỏi: Does everyone get to see the color of a train card drawn from the pile?
  - Lý do chấm: The Chatbot Answer incorrectly states that players see the colors of cards drawn from the pile, while the Verified Reference Answer specifies that drawn cards are hidden.
- **[se_095 | `uno`]** corr=`0.0` | verd=`1.0` | faith=`1.0` | docs=`['uno__game-rules', 'uno__index', 'uno__cards']`
  - Câu hỏi: In UNO, is it legal to throw a Draw 4 card that you just picked up on purpose?
  - Lý do chấm: The Chatbot Answer incorrectly states that playing a Wild Draw 4 card just drawn is legal, contradicting the Verified Reference Answer which states it is illegal.
- **[se_002 | `carcassonne`]** corr=`0.0` | verd=`None` | faith=`1.0` | docs=`['carcassonne__index', 'carcassonne__game-rules']`
  - Câu hỏi: There seem to be several different scoring systems for fields/cities in Carcassonne -- which is correct?
  - Lý do chấm: The Chatbot Answer abstains from providing a concrete ruling, whereas the Verified Reference Answer gives specific details about the scoring changes across editions.
