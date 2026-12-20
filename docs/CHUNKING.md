# Thiết kế chunking

`scripts/chunk_sections.py` là CLI mỏng gọi `boardgame_rag.chunking.main()` qua `src/boardgame_rag/chunking/__init__.py`. Thuật toán nằm tại `src/boardgame_rag/chunking/chunker.py`; `models.py` định nghĩa `ChunkingConfig` và hợp đồng `ChunkRecord`. Lệnh tạo retrieval chunks từ `structured_sections.jsonl`; nó không đọc quarantine và không thay đổi file Markdown hoặc manifest nguồn.

## Quy tắc chia

- Chia trong từng section, không gộp qua document hoặc heading boundary. Mỗi chunk nhận context prefix gồm tên game, tài liệu và heading path để có thể đứng riêng khi retrieval.
- Dùng tokenizer của `BAAI/bge-base-en-v1.5` để đếm thật, mục tiêu mặc định **480 token** (dưới giới hạn model 512 để chừa khoảng an toàn), overlap **80 token**. Overlap chỉ lấy lại các block trọn vẹn ở ranh giới chunk và chỉ trong cùng section.
- Giữ paragraph cùng nhau; nếu quá dài, tách ở ranh giới câu. Giữ list item và các dòng con đi cùng nhau; bảng quá lớn được chia theo hàng và lặp lại header. Nếu một hàng đơn lẻ vẫn quá dài, tách hàng theo từ để bảo đảm giới hạn và giữ nội dung.
- Nếu một paragraph, list item, bảng hoặc block khác vẫn vượt giới hạn sau khi chia theo cấu trúc, tách tiếp theo dòng/từ để không tạo chunk vượt giới hạn tokenizer; giữ lại nội dung và line range nguồn.
- Gắn lại metadata nguồn/game/edition/expansion, document và section ID, heading path, source line range, marker heuristic và content hashes vào từng chunk.

## Ước lượng kích thước

Chunker tải tokenizer đã chọn từ Hugging Face cache (lần đầu cần tải model tokenizer) và đếm cùng special tokens như encoder. `CHUNK_CHARS_PER_TOKEN` chỉ là fallback khi hàm thư viện được gọi ngoài CLI mà chưa cấu hình tokenizer. Có thể điều chỉnh giới hạn/overlap trong `src/boardgame_rag/config.py`; các marker điều kiện/ngoại lệ từ G vẫn là gợi ý heuristic.

## Chạy thủ công

Sau khi có `structured_sections.jsonl` và cài `requirements.txt`, chạy từ repository root. Chỉnh default cấu hình trong `config.py` hoặc truyền tham số CLI:

```powershell
.venv\Scripts\python.exe scripts\chunk_sections.py
```

Thay giới hạn khi cần, ví dụ `--max-tokens 400 --overlap-tokens 60`. Output là `data/processed/chunks.jsonl`; thống kê và chunk vượt giới hạn là `data/processed/chunk_report.json`. Artifact hiện đã được sinh (**8.159 chunk**); chạy lại lệnh trên khi cập nhật corpus hoặc đổi tham số chunking.
