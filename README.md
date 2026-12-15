# Board Game Rules RAG

Dự án đồ án môn học xây dựng chatbot RAG hỏi đáp luật board game và hỗ trợ phân tích tình huống gây tranh cãi. Mục tiêu là trả lời dựa trên tài liệu có dẫn nguồn, phân biệt luật chính thức, FAQ/ruling và diễn giải cộng đồng, đồng thời nêu rõ edition/expansion khi dữ liệu có thông tin.

## Tình trạng

- Corpus đã chuẩn hóa cho 50 game, gồm 571 tài liệu hoạt động; 3 tài liệu được cách ly trong `data/processed/quarantine/`.
- Đã có ingestion bundle, trích xuất cấu trúc luật (7.689 section), chunking (8.159 chunk), classifier truy vấn và bước chuẩn hóa/dịch truy vấn.
- Query rewriter nạp trực tiếp `models/Qwen3-4B-Q4_K_M.gguf` bằng `llama-cpp-python`; chưa tích hợp vào retrieval/API.
- Đã chọn `BAAI/bge-base-en-v1.5` (768 chiều), index vector vào Qdrant, có hybrid retrieval BM25/vector và bước dựng context có citation; chưa tích hợp answer LLM hoặc API.
- Chưa có sinh câu trả lời, backend API, frontend hay bộ đánh giá retrieval/RAG hoàn chỉnh.

## Cấu trúc

```text
src/boardgame_rag/   Logic RAG, cấu hình và hợp đồng dữ liệu
  config.py          Đường dẫn và tham số mặc định tập trung
  structure/         Trích xuất section luật
  chunking/          Tạo retrieval chunks
  query/             Phân loại, chuẩn hóa và dịch truy vấn
  embedding/         Tạo vector embedding cho chunk và query
  retrieval/         Tìm Qdrant và tra chunk text/metadata theo ID
  context/           Chọn chunk, gắn citation và dựng context có giới hạn
scripts/             CLI wrappers
data/processed/      Corpus chuẩn hóa và artifact đã sinh
Qdrant               Chỉ vector và payload ID/filter; Docker volume riêng
docs/                Roadmap, schema và hướng dẫn
models/              GGUF cục bộ (bị Git bỏ qua)
```

## Chạy các bước hiện có

Từ thư mục gốc, dùng Python trong virtual environment:

```powershell
.venv\Scripts\python.exe scripts\extract_structure.py
.venv\Scripts\python.exe scripts\chunk_sections.py
.venv\Scripts\python.exe scripts\classify_query.py "Trong Catan, nếu hết đường thì sao?"
```

Để khởi động Qdrant, cài client và index các chunk (embedding được ghi thẳng vào Qdrant; text vẫn ở `chunks.jsonl`):

```powershell
docker compose up -d qdrant
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\embed_chunks.py
```

Lần đầu chạy sẽ tải model từ Hugging Face. Chunker dùng tokenizer BGE với mục tiêu 480 token; nếu còn chunk vượt giới hạn 512 token, embedder sẽ dừng trước khi ghi vào Qdrant. Khi thay đổi chunk, chạy lại `scripts/chunk_sections.py` trước khi index. Dùng `--recreate` để xóa và dựng lại collection. Retrieval kết hợp BM25 và vector bằng RRF; dùng `--dense-only` để so sánh. Để xem các đoạn kèm citation và metadata nguồn đã chọn cho LLM, chạy `scripts/assemble_context.py "Can I build a road through an opponent's settlement?" --game-id catan --limit 2`. Xem [`docs/RETRIEVAL.md`](docs/RETRIEVAL.md) và [`docs/CONTEXT_ASSEMBLY.md`](docs/CONTEXT_ASSEMBLY.md).

Để chạy query rewriter, cài dependencies từ `requirements.txt` và đặt GGUF tại đường dẫn trong `src/boardgame_rag/config.py`:

```powershell
.venv\Scripts\python.exe scripts\rewrite_query.py "Trong Catan, nếu hết đường thì sao?"
```

`requirements.txt` là file dependency duy nhất, mặc định chọn wheel CUDA cho Windows có NVIDIA. Máy chỉ có CPU có thể thay wheel `llama-cpp-python` theo hướng dẫn tại [`docs/QUERY_CLASSIFICATION.md`](docs/QUERY_CLASSIFICATION.md). Cài bằng Python của virtual environment. Xem roadmap tại [`docs/PROJECT_TODO.md`](docs/PROJECT_TODO.md), kiến trúc tại [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md).

## Dữ liệu và nguồn

Corpus hiện có một số nguồn tham khảo bên thứ ba; tính chính thức và quyền tái phân phối chưa được xác minh. Khi tài liệu không đủ để xác định edition hoặc ruling, hệ thống cần nêu bất định thay vì tự kết luận. Xem [`docs/SOURCE_POLICY.md`](docs/SOURCE_POLICY.md) và [`docs/DATA_SCHEMA.md`](docs/DATA_SCHEMA.md).
