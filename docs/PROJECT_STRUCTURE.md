# Cấu trúc dự án Board Game Rules RAG

Tài liệu này mô tả kiến trúc mục tiêu và phân chia trách nhiệm giữa package xử lý cốt lõi với các lệnh chạy trong `scripts/`. Chỉ những thư mục đã có trong repository mới được xem là hiện thực; phần còn lại là hướng mở rộng.

## Tổng quan

```text
src/
  api/                         # FastAPI backend (/health, /games, /chat, /sources, /feedback)
  boardgame_rag/               # Logic RAG và hợp đồng dữ liệu
    config.py                  # Đường dẫn và tham số mặc định toàn project
    structure/                 # Trích xuất section từ luật Markdown
    chunking/                  # Quy tắc chia retrieval chunk
    query/                     # Phân loại, chuẩn hóa và dịch truy vấn Việt → Anh
    embedding/                 # Sentence Transformers encode chunks/query
    retrieval/                 # Qdrant vectors, BM25/RRF, reranker và lookup chunk store
    context/                   # Chọn chunk, khử trùng lặp, citation và context budget
    generation/                # Prompt, JSON schema và sinh câu trả lời có citation
    evaluation/                # Crawl Q&A forum, bộ 4 metric và runner đánh giá RAG
scripts/                       # CLI mỏng, gọi package qua __init__.py
data/processed/                # Corpus chuẩn hóa và artifact sinh ra
data/eval/                     # Golden eval dataset và kết quả đánh giá
docs/                          # Kiến trúc, roadmap, quyết định dữ liệu
frontend/                      # Giao diện chat Next.js (TypeScript + Tailwind CSS)
tests/                         # Unit & API tests (pytest)
models/                        # GGUF cục bộ (bị Git bỏ qua)
```

## Package cốt lõi và scripts

`src/boardgame_rag/config.py` là nguồn mặc định tập trung cho đường dẫn dữ liệu và tham số dùng chung của toàn project. Module tính năng import cấu hình từ đây; model riêng vẫn đặt gần module để khai báo hợp đồng dữ liệu/kiểm tra giá trị. Ví dụ, quy tắc chia nằm trong `chunking/chunker.py`, `chunking/models.py` định nghĩa `ChunkingConfig` và `ChunkRecord`, còn mục tiêu chunk 480 token theo tokenizer BGE/80 overlap nằm trong `config.py`.

Mỗi package con công khai API qua `__init__.py`. File trong `scripts/` chỉ thiết lập đường dẫn import và chuyển quyền điều khiển cho API đó; không nhân đôi thuật toán. Ví dụ chạy `scripts/chunk_sections.py` sẽ gọi `boardgame_rag.chunking.main()`.

Luồng dữ liệu hiện có: Markdown hoạt động trong `data/processed/docs/<game>/` và `manifest.jsonl` → trích section thành `structured_sections.jsonl` → chunk thành `chunks.jsonl`. `quarantine/` không tham gia luồng này. Artifact được sinh vào `data/processed/`, không xem là mã nguồn.

Hiểu truy vấn nằm trong package `boardgame_rag/query/`: classifier rule-based nhận diện game/intent/phase; `rewriter.py` chuẩn hóa tiếng Việt rồi dịch tiếng Anh bằng LLM local (`Qwen3-4B-Q4_K_M.gguf`). `embedding/` encode chunk và query bằng `BAAI/bge-base-en-v1.5`; `retrieval/` kết hợp BM25/vector (RRF) + cross-encoder rerank rồi ánh xạ `chunk_id` về full chunk trong `chunks.jsonl`; `context/` khử trùng lặp, áp budget và dựng citation bundle; `generation/` sinh câu trả lời JSON có citation; `evaluation/` cung cấp bộ 4 metric và runner đánh giá. Qdrant payload không chứa text; chunk store là nguồn chuẩn cho nội dung và metadata.

## Mở rộng kiến trúc

Các endpoint REST nằm trong `src/api/`, giao diện web trong `frontend/`, kiểm thử trong `tests/`, và lệnh vận hành trong `scripts/`. Tiếp tục đặt logic thuật toán/cấu hình mới trong `boardgame_rag/` và giữ `config.py` làm nguồn mặc định duy nhất.

## Điểm bắt đầu

- Quy tắc và giới hạn chunk: `docs/CHUNKING.md`.
- Schema corpus: `docs/DATA_SCHEMA.md`.
- Kế hoạch và trạng thái: `docs/PROJECT_TODO.md`.
- Thay đổi thuật toán: package trong `src/boardgame_rag/`; thay đổi giao diện lệnh: wrapper trong `scripts/`.
