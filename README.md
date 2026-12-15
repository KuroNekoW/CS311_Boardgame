# Board Game Rules RAG

Dự án đồ án môn học xây dựng chatbot RAG hỏi đáp luật board game và hỗ trợ phân tích tình huống gây tranh cãi. Mục tiêu là trả lời dựa trên tài liệu có dẫn nguồn, phân biệt luật chính thức, FAQ/ruling và diễn giải cộng đồng, đồng thời nêu rõ edition/expansion khi dữ liệu có thông tin.

## Tình trạng

- Corpus đã chuẩn hóa cho 50 game, gồm 571 tài liệu hoạt động; 3 tài liệu được cách ly trong `data/processed/quarantine/`.
- Đã có ingestion bundle, trích xuất cấu trúc luật (7.689 section), chunking (8.159 chunk), classifier truy vấn và bước chuẩn hóa/dịch truy vấn.
- Query rewriter nạp trực tiếp `models/Qwen3-4B-Q4_K_M.gguf` bằng `llama-cpp-python`; chưa tích hợp vào retrieval/API.
- Chưa có embedding, vector index/retrieval, sinh câu trả lời, backend API, frontend hay bộ đánh giá hoàn chỉnh.

## Cấu trúc

```text
src/boardgame_rag/   Logic RAG, cấu hình và hợp đồng dữ liệu
  config.py          Đường dẫn và tham số mặc định tập trung
  structure/         Trích xuất section luật
  chunking/          Tạo retrieval chunks
  query/             Phân loại, chuẩn hóa và dịch truy vấn
scripts/             CLI wrappers
data/processed/      Corpus chuẩn hóa và artifact đã sinh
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

Để chạy query rewriter, cài `llama-cpp-python` và đặt GGUF tại đường dẫn trong `src/boardgame_rag/config.py`:

```powershell
python -m pip install -r requirements\query-cpu.txt
.venv\Scripts\python.exe scripts\rewrite_query.py "Trong Catan, nếu hết đường thì sao?"
```

Máy CPU dùng `requirements\query-cpu.txt`; Windows + Python 3.12 + RTX 3070 dùng `requirements\query-cuda-cu124.txt`. Cài bằng chính Python của virtual environment. Chi tiết và xử lý sự cố ở [`docs/QUERY_CLASSIFICATION.md`](docs/QUERY_CLASSIFICATION.md). Xem roadmap tại [`docs/PROJECT_TODO.md`](docs/PROJECT_TODO.md), kiến trúc tại [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md).

## Dữ liệu và nguồn

Corpus hiện có một số nguồn tham khảo bên thứ ba; tính chính thức và quyền tái phân phối chưa được xác minh. Khi tài liệu không đủ để xác định edition hoặc ruling, hệ thống cần nêu bất định thay vì tự kết luận. Xem [`docs/SOURCE_POLICY.md`](docs/SOURCE_POLICY.md) và [`docs/DATA_SCHEMA.md`](docs/DATA_SCHEMA.md).
