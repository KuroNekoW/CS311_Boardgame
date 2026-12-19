# Roadmap dự án Board Game Rules RAG

Tài liệu này là checklist từ khởi động đến vận hành chatbot RAG trả lời câu hỏi luật board game và phân tích tình huống tranh cãi. Kiến trúc mục tiêu kế thừa cách chia module trong `PROJECT_STRUCTURE.md`, nhưng toàn bộ thuật ngữ, dữ liệu và tiêu chí phải phù hợp với board game. Các mục chưa được kiểm chứng đều để mở; chỉ đánh dấu hoàn thành khi có thay đổi và bằng chứng kiểm tra tương ứng.

## Hiện trạng đã biết

- Checkout có pipeline dữ liệu/embedding/retrieval cục bộ một phần và dữ liệu tại `data/processed/`; chưa có API, frontend hay bộ đánh giá retrieval/RAG hoàn chỉnh.
- Crawl gốc ghi 574 tài liệu; sau chuẩn hóa có 571 tài liệu hoạt động và 3 bản cách ly. Xem `DATA_AUDIT.md`.
- Crawl report gốc ghi 7 cảnh báo và 2 lỗi; đã phân loại trong `DATA_AUDIT.md`, các tài liệu không dùng được đã được bỏ qua/cách ly.
- Tất cả URL trong manifest thuộc một site tham khảo bên thứ ba; nguồn chính thức và quyền sử dụng chưa được xác minh.

Trạng thái: `[x]` hoàn thành và đã kiểm tra; `[~]` đã làm một phần, còn việc cụ thể ghi kèm; `[ ]` chưa bắt đầu.

## Checklist A–Z

- [x] **A — Chốt mục tiêu và phạm vi:** xác định nhóm người dùng, câu hỏi MVP, tiếng Việt mặc định, citation, hành vi khi thiếu edition/nguồn và giới hạn; xem `PRODUCT_SCOPE.md`.
- [x] **B — Quy định nguồn và quyền sử dụng:** chính sách đồ án nội bộ, phân cấp nguồn, provenance và trạng thái `pending_review` được áp dụng; xem `SOURCE_POLICY.md`. Chưa xác minh quyền để tái phân phối corpus thô.
- [x] **C — Kiểm kê corpus:** phân loại 7 cảnh báo/2 lỗi, loại trang lỗi/thiếu và cách ly tài liệu hỏng/không có nội dung luật; xem `DATA_AUDIT.md`.
- [x] **D — Thiết kế schema:** ghi rõ hợp đồng manifest/game metadata, enum, trường provenance và quy ước đường dẫn; schema v1 đã được áp dụng vào corpus hiện tại. Xem `DATA_SCHEMA.md`.
- [x] **E — Chuẩn hóa dữ liệu:** chuẩn hóa 571 tài liệu hoạt động và metadata schema v1 bằng `scripts/normalize_corpus.py`; 3 tài liệu được giữ riêng trong quarantine, xem `DATA_AUDIT.md`.
- [x] **F — Xây ingestion có thể chạy lại:** `scripts/ingest_corpus.py` nhập bundle cục bộ, preview trước khi ghi, phát hiện trùng lặp/thay đổi, lưu log và archive bản cũ khi update; xem `INGESTION.md`. CLI đã được kiểm tra; chưa có bundle nguồn mới để chạy ingest thực tế.
- [x] **G — Trích xuất cấu trúc luật:** core tại `src/boardgame_rag/structure/` (model, extractor, public API); `scripts/extract_structure.py` là CLI wrapper. Tách section theo heading, gắn nhãn heuristic và giữ Markdown; xem `STRUCTURE_EXTRACTION.md`.
- [x] **H — Thiết kế chunking:** core/config/model tại `src/boardgame_rag/chunking/`; `scripts/chunk_sections.py` là CLI wrapper. Chia section-aware, giữ block/list/table, đếm bằng tokenizer BGE, mục tiêu 480 token và tách tiếp block quá dài; xem `CHUNKING.md`. Người dùng cần chạy lại chunker để cập nhật artifact.
- [~] **I — Phân loại và chuẩn bị truy vấn:** classifier heuristic nhận diện game/edition/expansion hint, phase và intent; adapter `llama-cpp-python` nạp GGUF Qwen3 4B trực tiếp để chuẩn hóa tiếng Việt rồi dịch sang tiếng Anh, giữ lại câu gốc. Còn cài/chạy model, đánh giá, tích hợp retrieval/API và rà soát bảo toàn thuật ngữ. Xem `QUERY_CLASSIFICATION.md`.
- [~] **J — Dựng kho truy hồi:** đã chọn `BAAI/bge-base-en-v1.5` (768 chiều, giới hạn 512 token); encoder upsert vector vào Qdrant với payload `chunk_id` và filter fields gọn, còn `chunks.jsonl` giữ full text/provenance. Người dùng báo đã chạy embedding/index thành công và các tài liệu đầu trong kết quả retrieval trông ổn; cần đánh giá rộng hơn trên truy vấn paraphrase và phiên bản khác.
- [~] **K — Tối ưu retrieval:** đã bổ sung BM25 trên chunk store, hợp nhất BM25/vector bằng RRF và rerank candidates bằng cross-encoder `BAAI/bge-reranker-base`; CLI có `--dense-only` và `--no-rerank` để so sánh. Chưa chạy model/đánh giá trên truy vấn chuẩn; còn rà exact term/paraphrase, tune candidate limit/RRF và xác nhận lợi ích của reranking; xem `RETRIEVAL.md`.
- [~] **L — Dựng ngữ cảnh trả lời:** đã thêm `ContextAssembler` và CLI để lọc theo game/edition/expansion, khử chunk/block lặp, bổ sung chunk liền kề, giới hạn context, giữ citation/source metadata và cảnh báo edition/nguồn chưa xác minh. Lần chạy thực tế có hai FAQ chunk sát câu hỏi nhưng còn chunk nhiễu; CLI hỗ trợ giảm `--limit`. Còn tune selection và tích hợp khi xây answer LLM; xem `CONTEXT_ASSEMBLY.md`.
- [~] **M — Sinh câu trả lời có căn cứ:** đã thêm prompt, JSON schema, kiểm tra cấu trúc/citation và CLI `scripts/answer_query.py` dùng GGUF local. Còn chạy thực tế và đánh giá độ grounded/citation; xem `ANSWER_GENERATION.md`.
- [ ] **N — Xử lý tranh chấp và bất định:** tách rõ luật được viết rõ, suy luận từ luật và cách chơi cộng đồng; trình bày cách hiểu khác nhau khi có căn cứ, hỏi lại khi thiếu edition, từ chối bịa ruling.
- [ ] **O — Guardrails và bảo mật:** giới hạn đầu vào/đầu ra, xử lý prompt injection trong tài liệu truy hồi, bảo vệ secrets, rate limit và kiểm soát log dữ liệu nhạy cảm.
- [ ] **P — Quản lý hội thoại:** lưu session tối thiểu cần thiết; dùng lịch sử để hiểu tham chiếu game/tình huống nhưng không trộn luật của phiên bản khác.
- [~] **Q — Xây API backend:** đã tạo FastAPI app tại `src/api/` (`health`, `games`, `chat`, `sources/{chunk_id}`, `feedback`), CORS, Pydantic schemas và service layer dùng chung 1 instance GGUF cho rewrite + answer; đã có test offline (`tests/test_api.py`). Còn chạy kiểm tra end-to-end với Qdrant/GGUF thật và bổ sung streaming nếu cần.
- [~] **R — Xây frontend:** đã dựng Next.js (TypeScript + Tailwind CSS) tại `frontend/` gồm sidebar chọn game/edition/expansion/language/rerank/top-k, khung chat, badge `answer_basis`, cảnh báo nguồn, nút feedback và bảng xem nguồn trích dẫn. Còn kiểm tra thực tế kết nối backend sống.
- [ ] **S — Tạo bộ câu hỏi đánh giá:** thu thập câu hỏi thật, câu hỏi paraphrase, tình huống ranh giới, câu hỏi thiếu thông tin và truy vấn không có nguồn; gán đáp án và nguồn chuẩn.
- [ ] **T — Định nghĩa đánh giá RAG:** đo recall/precision retrieval, độ đúng/đủ câu trả lời, tính đúng citation, groundedness, khả năng abstain và latency; đặt ngưỡng MVP.
- [ ] **U — Kiểm thử tự động:** unit test cho ingestion/chunking/retrieval/generation; integration test API và test hồi quy trên bộ đánh giá; cố định mẫu để so sánh thay đổi.
- [ ] **V — Quan sát và debug:** log request ID, truy vấn chuẩn hóa, nguồn được lấy, thời gian từng bước và lỗi; tạo chế độ debug nội bộ không lộ dữ liệu nhạy cảm.
- [~] **W — Đóng gói chạy local:** đã thêm Docker Compose cho Qdrant và một file `requirements.txt` hợp nhất; còn cấu hình ứng dụng/API/frontend, health checks và quy trình setup đầy đủ.
- [~] **X — Hoàn thiện tài liệu:** README giới thiệu phạm vi, cấu trúc và trạng thái hiện tại đã có; còn bổ sung hướng dẫn cài đặt/chạy ứng dụng, quy trình đánh giá và xử lý sự cố khi các thành phần tương ứng được triển khai.
- [ ] **Y — Pilot và cải tiến:** thử với người chơi, ghi nhận câu sai/thiếu nguồn, phân loại nguyên nhân và cập nhật corpus, retrieval hoặc prompt; chạy lại đánh giá hồi quy.
- [ ] **Z — Sẵn sàng phát hành và vận hành:** chốt phạm vi MVP, kiểm tra chất lượng/hiệu năng, backup và cập nhật index, theo dõi lỗi, quy trình rollback và kế hoạch mở rộng game.

## Thứ tự ưu tiên đề xuất

1. **Nền tảng dữ liệu:** A–E; xác minh corpus và nguồn trước khi làm chỉ mục.
2. **MVP RAG:** F–N và S–T; ưu tiên một nhóm game đại diện, citation rõ và hành vi an toàn khi luật mơ hồ.
3. **Sản phẩm dùng được:** O–R, U–X; hoàn thiện bảo mật, API, UI, kiểm thử và hướng dẫn chạy.
4. **Phát hành:** Y–Z; pilot, xử lý lỗi thực tế rồi mới mở rộng corpus/người dùng.

## Cách cập nhật checklist

Trước mỗi yêu cầu công việc, đọc mục liên quan và các phụ thuộc trong file này, rồi chọn hạng mục cần xử lý. Sau khi làm, cập nhật trạng thái hoặc ghi chú ngắn kèm đường dẫn/bằng chứng; không đánh dấu hoàn tất nếu chưa kiểm tra đầu ra. Nếu yêu cầu mới chưa có trong A–Z, thêm mục phù hợp và giữ roadmap đồng bộ với kiến trúc thực tế.

## Change log

Ghi một dòng cho mỗi yêu cầu đã thực hiện, kể cả thay đổi tài liệu. Nêu ngày, nội dung thay đổi và mã mục A–Z liên quan; nếu chưa liên quan mục nào, ghi `khác` và thêm mục roadmap khi cần. Chỉ ghi việc đã thực sự hoàn thành.

| Ngày | Thay đổi | Mục roadmap |
|---|---|---|
| 2026-12-14 | Tạo roadmap A–Z cho chatbot RAG luật board game; ghi nhận hiện trạng và vấn đề cần xác minh trong corpus. | A–Z (kế hoạch ban đầu) |
| 2026-12-14 | Cập nhật `AGENTS.md` để yêu cầu đọc roadmap và theo dõi trạng thái khi xử lý yêu cầu. | Quy tắc cập nhật checklist |
| 2026-12-14 | Thêm changelog và yêu cầu ghi lại mỗi yêu cầu đã hoàn tất, kể cả thay đổi tài liệu. | Change log; Quy tắc cập nhật checklist |
| 2026-12-14 | Thực hiện A–E: chốt phạm vi MVP, chính sách nguồn, audit corpus, thiết kế schema và xác minh đường dẫn `data/processed`; ghi các việc dữ liệu còn treo. | A–E |
| 2026-12-14 | Bỏ qua URL không thu thập được, cách ly 3 tài liệu lỗi/không phù hợp, sửa các chuỗi mojibake có thể phục hồi và migrate corpus hoạt động sang schema v1. | B, C, E |
| 2026-12-14 | Kiểm tra lại mục E: schema, front matter, đường dẫn, metrics, hash, UTF-8/LF và các dấu lỗi mã hóa; không phát hiện lỗi còn lại trong 571 tài liệu hoạt động. | E |
| 2026-12-14 | Xây CLI ingestion bundle cục bộ với preview/apply, phát hiện duplicate/conflict, archive version trước khi thay đổi, và ghi ingestion log; bổ sung quy trình sử dụng. | F |
| 2026-12-14 | Tạo extractor cấu trúc cho 571 tài liệu hoạt động; xuất sections kèm heading path, line range, features, heuristic rule markers và metadata provenance. | G |
| 2026-12-14 | Thiết kế chunking theo section/block, thêm script có giới hạn và overlap cấu hình được, giữ bảng/list và ghi nhận chunk oversize; để người dùng tự chạy. | H |
| 2026-12-14 | Tách logic trích xuất cấu trúc và chunking vào `src/boardgame_rag/`, thêm model/config và API export qua `__init__.py`; giữ scripts làm CLI wrapper, cập nhật sơ đồ kiến trúc. Không chạy pipeline chunking. | G, H, kiến trúc |
| 2026-12-14 | Tạo `src/boardgame_rag/config.py` làm nguồn cấu hình tập trung cho đường dẫn corpus/artifact và mặc định chunking; nối các module hiện có vào cấu hình và quy định cách dùng trong AGENTS.md. | H, kiến trúc |
| 2026-12-14 | Sửa lỗi khởi tạo `ChunkingConfig`: bỏ validator tham chiếu thuộc tính `chars_per_token` đã chuyển sang cấu hình tập trung và dùng ngưỡng tối thiểu từ `config.py`. Chưa chạy chunking. | H |
| 2026-12-14 | Tạo README tiếng Việt giới thiệu mục tiêu, corpus, artifact structure/chunks hiện có và các thành phần chatbot chưa triển khai; cập nhật mục X thành đang thực hiện. | X |
| 2026-12-15 | Thêm classifier heuristic độc lập cho game, edition/expansion hint, phase và intent; thêm schema/API, CLI mẫu và tài liệu giới hạn; chưa nối vào retrieval/API và chưa có đánh giá định lượng. | I |
| 2026-12-15 | Bổ sung hợp đồng/prompt LLM cho chuẩn hóa truy vấn tiếng Việt rồi dịch tiếng Anh, giữ riêng original/normalized/translated query và cấu hình suy luận tập trung; để model/provider chưa chọn và tắt rewrite cho tới khi có adapter. | I |
| 2026-12-15 | Chọn Qwen3 4B qua Ollama; thêm adapter HTTP local dùng structured JSON, tắt thinking, cấu hình context/timeout và CLI rewrite để chuẩn hóa tiếng Việt rồi dịch tiếng Anh. Chưa chạy model hay tích hợp retrieval. | I |
| 2026-12-15 | Cấu hình rewrite dùng alias Ollama `boardgame-query-qwen3-4b`; thêm `Modelfile` nhập `models/Qwen3-4B-Q4_K_M.gguf`, bỏ qua `models/` trong Git và cập nhật hướng dẫn chạy local. | I |
| 2026-12-15 | Replaced the Ollama adapter with `llama-cpp-python` for direct GGUF loading; updated config, CLI, CPU/CUDA setup docs, and removed `Modelfile`. Inference not run. | I, X |
| 2026-12-15 | Investigated the Windows `nmake` wheel-build failure: the CUDA 12.1 index did not provide a matching recent Windows wheel, so pip fell back to source. Switched to the official CUDA 12.4 Windows wheel, pinned version 0.3.37, and prohibited source builds. Installation was not run here. | I, X |
| 2026-12-15 | Documented the follow-up `WinError 0xc000001d`: GPU backend detection does not confirm model-context startup; added a clean reinstall path for the pinned Windows CUDA wheel and requests for CPU/package diagnostics if the native illegal-instruction error persists. | I, X |
| 2026-12-15 | Added a CPU-only, small-context initialization diagnostic to separate CPU instruction-set failures from CUDA initialization, documented backend system-info output, and corrected the adapter's installation hint to the CUDA 12.4 requirements file. | I, X |
| 2026-12-15 | Clarified the diagnostic step only initializes the model and does not generate a response; documented collection of CPU name and llama.cpp build details needed to distinguish CPU ISA from CUDA runtime failure. | I, X |
| 2026-12-15 | Matched the reported i5-12400F (AVX2-only per Intel) with the wheel's `AVX512=1` build flag as a likely native instruction-set mismatch; documented an AVX-variant runtime wheel option and its third-party status, pending user verification. | I, X |
| 2026-12-15 | Selected `BAAI/bge-small-en-v1.5` as the speed-oriented English retrieval embedder; recorded dimension, token limit, query instruction, normalization and runtime defaults in config/docs. Embedding generation and vector indexing remain unimplemented. | J, X |
| 2026-12-15 | Changed the embedding decision to `BAAI/bge-base-en-v1.5` (768 dimensions) after considering the 8,159-chunk corpus and RTX 3070; the raw float32 vector overhead remains small while the model card reports stronger retrieval than small. No vectors generated. | J, X |
| 2026-12-15 | Added Sentence Transformers embedding runner, CLI, dependency file, output path, atomic JSONL vector writing with provenance, and strict tokenizer length validation; documented the command. User installed the library; encoding was not run. | J, X |
| 2026-12-16 | Chuyển thiết kế sang lưu vector trực tiếp trong Qdrant, giữ text/provenance trong `chunks.jsonl`; thêm Docker Compose, indexer, filter payload nhỏ, lookup theo `chunk_id` và CLI retrieval. Chưa chạy Docker hoặc index. | J, W, X |
| 2026-12-16 | Sửa lỗi 41 chunk vượt 512 token: chunker dùng tokenizer BGE thật với mục tiêu 480 token và tách tiếp block dài; embedder cập nhật API đo dimension và tránh cảnh báo tokenizer khi validation không truncation. Chưa chạy lại chunking/index. | H, J, X |
| 2026-12-16 | Chẩn đoán log `device=cpu`: virtualenv có PyTorch `2.15.0+cpu`, không có CUDA runtime/torchvision; driver vẫn nhận RTX 3070 và CUDA 13.3. Ghi lệnh cài PyTorch CUDA 13.2 và bước xác nhận CUDA trước khi index. | J, X |
| 2026-12-16 | Người dùng xác nhận các tài liệu đầu từ retrieval trông ổn; ghi nhận smoke test ban đầu, chưa xem là đánh giá chất lượng đầy đủ. | J |
| 2026-12-16 | Bổ sung BM25 trên chunk store và Reciprocal Rank Fusion với vector candidates; thêm chế độ dense-only để so sánh, hướng dẫn kiểm tra exact terms/paraphrases. Chưa đánh giá định lượng. | K, X |
| 2026-12-16 | Xây `ContextAssembler`: áp filter phiên bản/game, thêm chunk cùng section, khử trùng lặp block overlap, tạo context bundle có source ID/citation, budget ký tự và cảnh báo khi trộn edition; thêm CLI và hướng dẫn. Chưa nối vào answer LLM. | L, X |
| 2026-12-16 | Rà output context thực tế: xác định hai FAQ chunk đầu liên quan và các kết quả sau nhiễu; thêm score/included chunk metadata, cảnh báo edition thiếu và thiếu nguồn official. Khóa `qdrant-client` về range tương thích với server 1.16.x để xử lý warning 1.20.1/1.16.3. | J, L, W, X |
| 2026-12-16 | Người dùng báo đã chạy embedding/index thành công; cập nhật trạng thái J, để bước kiểm tra retrieval smoke test và chất lượng kết quả tiếp theo. | J |
| 2026-12-16 | Gộp dependency embedding, Qdrant và query rewrite vào `requirements.txt`; cập nhật lệnh cài, tài liệu và thông báo lỗi, mặc định dùng CUDA trên Windows/NVIDIA. | I, J, W, X |
| 2026-12-16 | Thêm cross-encoder reranking sau BM25/vector RRF, giữ điểm retrieval để so sánh, thêm `--no-rerank`, cho context assembler ưu tiên thứ hạng rerank và cập nhật hướng dẫn. Model chưa được tải/chạy; cần đánh giá trước khi chốt cấu hình. | K, L, X |
| 2026-12-16 | Thêm answer generator dùng Qwen GGUF: prompt chống bịa và xử lý bất định, JSON schema, validation citation theo source labels, adapter và CLI retrieve→context→answer. Chưa chạy suy luận thực tế. | M, N, X |
| 2026-12-16 | Nối answer CLI với classifier và query rewriter để tự dịch query Việt-Anh, suy ra game/edition/expansion từ nội dung query và lọc retrieval tự động; cập nhật prompt không coi thiếu metadata edition đơn lẻ là thiếu bằng chứng. | I, M, N, X |
| 2026-12-16 | Sửa trường answer rỗng: prompt yêu cầu nội dung hiển thị trong mọi status; validation bổ sung câu trả lời mặc định cho thiếu bằng chứng hoặc chuyển câu hỏi làm rõ vào trường answer. | M |
| 2026-12-16 | Tách system prompt và JSON schema của generator thành hai file; viết lại quy tắc ưu tiên trả lời khi FAQ trực tiếp có bằng chứng, không abstain chỉ vì cảnh báo edition/nguồn phụ, và mặc định base game khi query không nêu expansion. | M, N |
| 2026-12-16 | Bổ sung quy tắc không được kết luận "không có luật/nguồn chính thức" chỉ từ việc retrieval chưa tìm thấy bằng chứng; chỉ mô tả giới hạn của context hiện có. | M, N |
| 2026-12-16 | Cho phép generator suy luận có giới hạn từ luật được truy xuất và đề xuất house rule khi nguồn không quy định tình huống; thêm `answer_basis` vào schema để phân biệt luật trực tiếp, diễn giải, đề xuất house rule và thiếu bằng chứng. | M, N |
| 2026-12-16 | Chuyển model GGUF mặc định cho query rewrite và answer sang Meta-Llama-3.1-8B-Instruct-Q6_K_L; giới hạn GPU offload 16 layer theo cấu hình RTX 3070 8 GB. Chưa chạy model mới. | I, M, W, X |
| 2026-12-20 | Thêm API FastAPI (`src/api/`) với endpoints `/health`, `/games`, `/chat`, `/sources/{chunk_id}`, `/feedback` và dùng chung 1 instance GGUF; thêm frontend Next.js + Tailwind (`frontend/`) có sidebar lọc, chat, citations panel và feedback; thêm `tests/test_api.py` (2/2 pass) và bổ sung `fastapi`, `uvicorn` vào `requirements.txt`. | Q, R, W |
| 2026-12-20 | Sửa tham số `Retriever(chunks=...)` trong `src/api/service.py`; chuẩn hóa citation ID (`[S1]` -> `S1`) trong `generator.py` và sửa UI dùng `chunk_ids[0]`; tối ưu lại prompt tại `answer_system.txt` và `query/rewriter.py` cho Meta-Llama-3.1-8B-Instruct. | I, M, Q, R |
| 2026-12-20 | Tối ưu độ trễ: chuyển model mặc định sang `Qwen3-4B-Q4_K_M.gguf` với `GPU_LAYERS=-1`, giảm `CONTEXT_MAX_CHARS` xuống `7_000`, tắt `CONTEXT_NEIGHBOR_WINDOW=0`, giới hạn `RERANKER_CANDIDATE_LIMIT=20` (batch 16), và thêm `timings_ms` từng bước vào `/chat` + UI. | I, K, L, M, Q, R |
| 2026-12-20 | Sửa lỗi GPU offload bị tắt ngầm trong `llama_cpp_adapter.py`: trên wheel dynamic-backend `0.4.10+cu124`, `llama_supports_gpu_offload()` trả `False` trước khi `Llama()` nạp `ggml-cuda.dll` nên luôn bị ép `n_gpu_layers=0` (chạy 100% CPU). Đã truyền thẳng `QUERY_REWRITE_GPU_LAYERS` kèm fallback CPU và log xác nhận `gpu_offload=True`. | I, M, Q |
| 2026-12-20 | Cập nhật `.gitignore` bổ sung artifact Next.js/Node.js (`frontend/node_modules`, `.next`, `out`, `next-env.d.ts`, `*.tsbuildinfo`), file `.env*` (giữ `*.example`) và file rác OS; giữ nguyên quy tắc cũ cho `data/`, `models/`, `AGENTS.md`. | R, W |
| 2026-12-20 | Cập nhật `README.md` đồng bộ với trạng thái mới: cấu trúc `src/api/`, `frontend/`, `tests/`, hướng dẫn chạy FastAPI + Next.js, cấu hình `Qwen3-4B-Q4_K_M.gguf` GPU offload và các tham số retrieval/context mới. | X |
