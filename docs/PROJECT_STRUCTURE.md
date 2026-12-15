# Cấu trúc dự án Board Game Rules RAG

Tài liệu này mô tả kiến trúc mục tiêu và phân chia trách nhiệm giữa package xử lý cốt lõi với các lệnh chạy trong `scripts/`. Chỉ những thư mục đã có trong repository mới được xem là hiện thực; phần còn lại là hướng mở rộng.

## Tổng quan

```text
src/
  api/                         # API backend (giai đoạn sau)
  boardgame_rag/               # Logic RAG và hợp đồng dữ liệu
    config.py                  # Đường dẫn và tham số mặc định toàn project
    structure/                 # Trích xuất section từ luật Markdown
    chunking/                  # Quy tắc chia retrieval chunk
    query/                     # Phân loại ý định và entity của truy vấn
    ingestion/ query/ ...      # Bổ sung theo roadmap
scripts/                       # CLI mỏng, gọi package qua __init__.py
data/processed/                # Corpus chuẩn hóa và artifact sinh ra
docs/                          # Kiến trúc, roadmap, quyết định dữ liệu
frontend/                      # Giao diện chat (giai đoạn sau)
tests/                         # Kiểm thử module và tích hợp (giai đoạn sau)
```

## Package cốt lõi và scripts

`src/boardgame_rag/config.py` là nguồn mặc định tập trung cho đường dẫn dữ liệu và tham số dùng chung của toàn project. Module tính năng import cấu hình từ đây; model riêng vẫn đặt gần module để khai báo hợp đồng dữ liệu/kiểm tra giá trị. Ví dụ, quy tắc chia nằm trong `chunking/chunker.py`, `chunking/models.py` định nghĩa `ChunkingConfig` và `ChunkRecord`, còn mặc định 500 token ước lượng/80 overlap nằm trong `config.py`.

Mỗi package con công khai API qua `__init__.py`. File trong `scripts/` chỉ thiết lập đường dẫn import và chuyển quyền điều khiển cho API đó; không nhân đôi thuật toán. Ví dụ chạy `scripts/chunk_sections.py` sẽ gọi `boardgame_rag.chunking.main()`.

Luồng dữ liệu hiện có: Markdown hoạt động trong `data/processed/docs/<game>/` và `manifest.jsonl` → trích section thành `structured_sections.jsonl` → chunk thành `chunks.jsonl`. `quarantine/` không tham gia luồng này. Artifact được sinh vào `data/processed/`, không xem là mã nguồn.

Hiểu truy vấn nằm trong package `boardgame_rag/query/`: classifier rule-based nhận diện game/intent/phase; `rewriter.py` định nghĩa hợp đồng prompt cho chuẩn hóa tiếng Việt rồi dịch tiếng Anh bằng LLM được inject. Chưa chọn adapter/model, nên query rewrite chưa chạy trong pipeline và chưa được nối vào retrieval/API.

## Mở rộng kiến trúc

Khi triển khai retrieval, generation hoặc API, tạo module tập trung tương ứng trong `boardgame_rag/`, giữ endpoint trong `src/api/`, UI trong `frontend/`, và lệnh vận hành trong `scripts/`. Thiết lập, phụ thuộc và test command thực tế cần được ghi trong README khi các thành phần đó được thêm.

## Điểm bắt đầu

- Quy tắc và giới hạn chunk: `docs/CHUNKING.md`.
- Schema corpus: `docs/DATA_SCHEMA.md`.
- Kế hoạch và trạng thái: `docs/PROJECT_TODO.md`.
- Thay đổi thuật toán: package trong `src/boardgame_rag/`; thay đổi giao diện lệnh: wrapper trong `scripts/`.
