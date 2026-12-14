# Báo cáo kiểm kê và chuẩn hóa corpus

Ngày cập nhật: 2026-12-14. Crawl gốc ghi 574 tài liệu ứng viên cho 50 game. Sau kiểm tra, manifest hoạt động có 571 tài liệu; 3 tài liệu được chuyển sang vùng cách ly, giữ bản gốc và lý do trong `excluded_docs.jsonl`.

## Dữ liệu hoạt động

- Có 571 file Markdown khớp 571 record trong `manifest.jsonl`; mọi `file_path` tồn tại khi ghép `crawl_report.output_dir` (`data`) với đường dẫn tương đối trong record. ID duy nhất, game folder và tên file khớp metadata.
- `games_metadata.jsonl` có 50 game; `alternate_names` là mảng, `year` là số nguyên, và `official_site` trống được chuẩn hóa thành null.
- Manifest và metadata dùng `schema_version: 1`. Mọi tài liệu hiện tại đến từ `www.ultraboardgames.com`, được gán `source_tier: secondary_reference` và `rights_status: pending_review`; không có nguồn nào được coi là chính thức chỉ dựa vào loại tài liệu.
- Chuẩn hóa 571 file thành UTF-8/LF, thay 278 chuỗi mojibake đã nhận diện chắc chắn (chủ yếu dấu ellipsis trong preview cùng một số tên riêng), rồi tính lại `char_count`, `word_count`, `heading_count` và SHA-256 `content_hash` từ nội dung sau front matter.
- Các đường dẫn crawl tiếp tục dùng quy ước: `output_dir` tương đối từ root (`data`), `file_path` tương đối từ `output_dir` (`processed/docs/...`).

## Tài liệu bị bỏ qua/cách ly

Ba tài liệu đã được chuyển khỏi `docs/` để không lọt vào lần lập chỉ mục kế tiếp:

| Tài liệu | Lý do |
|---|---|
| `catan__index` | Sáu tiêu đề chứa tổng cộng 12 ký tự U+FFFD; không thể phục hồi nguyên văn từ nguồn hiện có. |
| `stone-age__index` | Có tên thay thế bị lỗi mã hóa, không thể khôi phục chắc chắn. |
| `dominion__variants` | Chỉ là danh sách liên kết ngắn, không có nội dung luật của các biến thể. |

File gốc nằm trong `quarantine/docs/<game>/`; record gốc và lý do nằm trong `excluded_docs.jsonl`. Năm URL soft-404 và hai URL lỗi redirect vốn không có trong manifest nên tiếp tục bị bỏ qua, không tạo record giả.

## Cảnh báo được xử lý

- Cảnh báo ngắn của Dominion được giải quyết bằng cách cách ly trang link-index.
- Cảnh báo Machi Koro về “Continue Reading” là false positive: cụm tương tự nằm trong câu luật “continue reading cards”, không phải marker quảng cáo. Tài liệu được giữ.
- Dấu ellipsis mojibake và các chuỗi accent có thể phục hồi xác định được chuẩn hóa; các chuỗi không thể phục hồi được cách ly thay vì đoán.

## Cách chạy lại

Xem trước thay đổi: `.venv\Scripts\python.exe scripts\normalize_corpus.py`. Áp dụng: `.venv\Scripts\python.exe scripts\normalize_corpus.py --apply`. Script kiểm tra JSONL, ID và đường dẫn trước khi ghi; tài liệu bị loại được lưu trong quarantine.
