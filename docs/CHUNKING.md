# Thiết kế chunking

`scripts/chunk_sections.py` là CLI mỏng gọi `boardgame_rag.chunking.main()` qua `src/boardgame_rag/chunking/__init__.py`. Thuật toán nằm tại `src/boardgame_rag/chunking/chunker.py`; `models.py` định nghĩa `ChunkingConfig` và hợp đồng `ChunkRecord`. Lệnh tạo retrieval chunks từ `structured_sections.jsonl`; nó không đọc quarantine và không thay đổi file Markdown hoặc manifest nguồn.

## Quy tắc chia

- Chia trong từng section, không gộp qua document hoặc heading boundary. Mỗi chunk nhận context prefix gồm tên game, tài liệu và heading path để có thể đứng riêng khi retrieval.
- Gom các block Markdown liền kề đến mục tiêu mặc định **500 token ước lượng**, overlap mặc định **80 token ước lượng**. Overlap chỉ lấy lại các block trọn vẹn ở ranh giới chunk và chỉ trong cùng section.
- Giữ paragraph cùng nhau; nếu quá dài, tách ở ranh giới câu. Giữ list item và các dòng con đi cùng nhau; bảng quá lớn được chia theo hàng và lặp lại header. Không cắt hàng bảng hoặc âm thầm bỏ nội dung.
- Nếu một block không thể chia mà vẫn vượt giới hạn, giữ nó thành chunk oversize và ghi lý do trong chunk/report.
- Gắn lại metadata nguồn/game/edition/expansion, document và section ID, heading path, source line range, marker heuristic và content hashes vào từng chunk.

## Ước lượng kích thước

Chưa chọn embedding model/tokenizer, nên script tạm ước lượng `ceil(số ký tự / 4)`. Đây không phải token count chính xác. Trước khi dùng index thật, thay estimator bằng tokenizer của embedding model và điều chỉnh 500/80 dựa trên retrieval evaluation. Các marker điều kiện/ngoại lệ từ G vẫn là gợi ý heuristic.

## Chạy thủ công

Sau khi có `structured_sections.jsonl`, chạy từ repository root. Chỉnh default cấu hình trong `ChunkingConfig` hoặc truyền tham số CLI:

```powershell
.venv\Scripts\python.exe scripts\chunk_sections.py
```

Thay giới hạn khi cần, ví dụ `--max-tokens 400 --overlap-tokens 60`. Output là `data/processed/chunks.jsonl`; thống kê và chunk vượt giới hạn là `data/processed/chunk_report.json`. File này chưa được chạy; người phát triển có thể chọn tham số rồi tự chạy.
