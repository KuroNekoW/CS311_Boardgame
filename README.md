# Board Game Rules RAG

Dự án đồ án môn học xây dựng nền tảng chatbot RAG để hỏi đáp luật board game và hỗ trợ phân tích các tình huống chơi gây tranh cãi. Mục tiêu là trả lời dựa trên tài liệu có thể dẫn nguồn, phân biệt luật chính thức với FAQ/ruling và diễn giải cộng đồng, đồng thời chỉ rõ edition hoặc expansion áp dụng khi dữ liệu có thông tin đó. Đây là dự án học tập, không phải sản phẩm thương mại hay trọng tài thay thế.

## Tình trạng hiện tại

- Corpus đã chuẩn hóa cho **50 game**: **571 tài liệu hoạt động**; 3 tài liệu được cách ly trong `data/processed/quarantine/` và không đưa vào pipeline.
- Manifest, metadata game, crawl report và dữ liệu Markdown chuẩn hóa nằm trong `data/processed/`.
- Đã có ingestion bundle cục bộ với chế độ preview/apply và audit dữ liệu; hướng dẫn ở `docs/INGESTION.md`.
- Đã trích xuất **7.689 section** vào `data/processed/structured_sections.jsonl`.
- Đã tạo **8.159 chunk** tại `data/processed/chunks.jsonl`; báo cáo ở `data/processed/chunk_report.json`. Báo cáo hiện ghi 12 chunk vượt giới hạn do block không thể chia an toàn.
- Mã trích xuất cấu trúc và chunking ở `src/boardgame_rag/`; các file trong `scripts/` là CLI wrapper. Tham số và đường dẫn mặc định tập trung ở `src/boardgame_rag/config.py`.

Chatbot chạy được đầu-cuối hiện **chưa có**: query routing, embedding, vector index/retrieval, generation, backend API và frontend chưa được xây dựng. Chưa có dependency manifest hoặc test suite. Xem roadmap đầy đủ và trạng thái mới nhất tại [`docs/PROJECT_TODO.md`](docs/PROJECT_TODO.md).

## Cấu trúc chính

```text
src/boardgame_rag/       Logic RAG, cấu hình và hợp đồng dữ liệu
  config.py              Đường dẫn và tham số mặc định
  structure/             Trích xuất cấu trúc section từ luật
  chunking/              Chia section thành retrieval chunk
scripts/                 Lệnh CLI cho các tác vụ dữ liệu
data/processed/          Corpus chuẩn hóa và artifact đã sinh
docs/                   Roadmap, schema, chính sách nguồn và hướng dẫn
```

Chi tiết kiến trúc ở [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md). Các quy tắc chunking ở [`docs/CHUNKING.md`](docs/CHUNKING.md).

## Chạy các bước dữ liệu

Chạy lệnh từ thư mục gốc repository trong PowerShell. Ví dụ dùng Python trong virtual environment:

```powershell
.venv\Scripts\python.exe scripts\extract_structure.py
.venv\Scripts\python.exe scripts\chunk_sections.py
```

Trích xuất cấu trúc tạo `structured_sections.jsonl` và `structure_report.json`. Chunking tạo `chunks.jsonl` và `chunk_report.json`. Giá trị mặc định là 500 token ước lượng, overlap 80; có thể truyền `--max-tokens` và `--overlap-tokens`. Ước lượng hiện dùng `ceil(số ký tự / 4)`, chưa phải tokenizer của embedding model.

Muốn xem trước chuẩn hóa corpus hoặc nhập bundle mới, đọc `docs/DATA_AUDIT.md` và `docs/INGESTION.md` trước khi chạy script tương ứng. Không dùng nội dung quarantine làm đầu vào.

## Dữ liệu và nguồn

Manifest và mỗi tài liệu giữ provenance như URL, loại nguồn, game, edition/expansion khi đã biết. Một phần corpus hiện đến từ nguồn tham khảo bên thứ ba; tính chính thức và quyền tái phân phối chưa được xác minh. Xem [`docs/SOURCE_POLICY.md`](docs/SOURCE_POLICY.md) và [`docs/DATA_SCHEMA.md`](docs/DATA_SCHEMA.md). Khi dữ liệu chưa đủ để xác định edition hoặc ruling, hệ thống dự kiến sẽ nêu rõ bất định thay vì tự kết luận.
