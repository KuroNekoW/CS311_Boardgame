# Trích xuất cấu trúc tài liệu luật

`scripts/extract_structure.py` là CLI mỏng gọi API qua `src/boardgame_rag/structure/__init__.py`. Logic ở `structure/extractor.py`, hợp đồng dữ liệu section ở `structure/models.py`. Extractor đọc tài liệu hoạt động trong `manifest.jsonl`, tách phần thân Markdown theo heading, lưu heading path/cấp heading và giữ nguyên nội dung Markdown của từng mục. Danh sách và bảng được giữ nguyên trong `markdown_content`; `markdown_features` ghi nhận loại cấu trúc tìm thấy.

Script gán nhãn heading theo heuristic: `components`, `setup`, `turn_order`, `game_flow`, `actions`, `scoring`, `objective`, `variant_mode`, `faq_errata`, `strategy`, `overview`, hoặc `other`. Các cụm điều kiện, ngoại lệ và giới hạn được ghi thành `heuristic_rule_markers` kèm số dòng và trích đoạn. Đây là gợi ý để chunking/đánh giá, không phải xác nhận ngữ nghĩa hay phán quyết luật.

Chạy từ repository root:

```powershell
.venv\Scripts\python.exe scripts\extract_structure.py
```

Đầu ra là `data/processed/structured_sections.jsonl` và thống kê tại `data/processed/structure_report.json`. Mỗi record mang theo `doc_id`, `game_id`, nguồn, tier, trạng thái quyền sử dụng, edition/expansion nếu đã biết, line range và hash nội dung. Các marker điều kiện/ngoại lệ là heuristic; cần xác nhận trước khi dùng như luật. Quarantine không được đọc. Đây là intermediate có cấu trúc; chưa chia theo giới hạn token và chưa tạo vector index.
