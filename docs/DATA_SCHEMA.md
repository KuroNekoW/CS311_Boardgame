# Quy ước schema dữ liệu

Schema v1 dùng cho corpus đã chuẩn hóa và ingestion/index. Trường chưa biết để null hoặc `unknown`; không suy đoán edition, nguồn chính thức hay ngày truy cập.

## Đường dẫn

`crawl_report.json.output_dir` là thư mục tương đối từ repository root (hiện `data`). `manifest.jsonl.file_path` tương đối với `output_dir` (ví dụ `processed/docs/<game_id>/<doc_id>.md`). Ghép hai giá trị để lấy file. Chỉ tài liệu trong manifest hoạt động mới được lập chỉ mục.

## `manifest.jsonl`

Mỗi dòng là một tài liệu với `schema_version` (= 1), `doc_id` ổn định/duy nhất, `game_id`, `game_name`, `doc_type`, `title`, `language`, `source_url`, `source_name`, `source_tier`, `rights_status`, `file_path`, `discovered_via`, `edition`, `expansion_id`, `published_at`, `retrieved_at`, `section`, `page`, `content_hash`, `char_count`, `word_count` và `heading_count`. Các trường chưa biết vẫn có mặt với null.

Enum `doc_type`: `base_rules`, `overview`, `expansion`, `variant_mode`, `tips_strategy`, `expansion_index`, `faq_errata`. `source_tier`: `publisher_official`, `official_organized_play`, `secondary_reference`, `community`, `unknown`. `rights_status`: `approved`, `pending_review`, `restricted`, `unknown`. `content_hash` là SHA-256 của Markdown UTF-8 đã chuẩn hóa. Các metric đếm phần thân sau khi bỏ front matter.

`authority_level` được giữ để truy vết dữ liệu cũ, không dùng làm xếp hạng mới vì định nghĩa ban đầu chưa rõ.

## Bundle ingestion và lịch sử

Trong bundle đầu vào, `manifest.jsonl.file_path` tính từ gốc bundle; ingestion ghi lại đường dẫn canonical tính từ `output_dir`. Ingestion tính lại hash/metrics, phát hiện ID/URL/hash trùng, lưu phiên bản cũ trong `history/` trước khi cập nhật, và ghi kết quả vào `ingestion_log.jsonl`. Record cũ trong `excluded_docs.jsonl` chỉ được gỡ khi có thao tác khôi phục rõ ràng.

Bundle có thể bỏ `content_hash`, `char_count`, `word_count` và `heading_count`; importer luôn tính lại các trường này từ Markdown. Các trường provenance còn lại phải có mặt, ghi null khi chưa biết.

## `games_metadata.jsonl`

Mỗi dòng là một game: `schema_version` (= 1), `game_id` duy nhất dạng slug, `game_name`, `alternate_names` (mảng chuỗi), `official_site` (URL hoặc null), `published_by`, `year` (số nguyên hoặc null). `players`, `playing_time`, `age`, `categories`, `difficulty`, `rating` và `popularity` là metadata mô tả tùy chọn; không suy ra luật từ chúng.

## Tài liệu bị loại

`excluded_docs.jsonl` lưu ID, lý do, đường dẫn gốc, đường dẫn cách ly và record manifest ban đầu. Nội dung tương ứng ở `quarantine/docs/`, ngoài thư mục tài liệu hoạt động. Không lập chỉ mục thư mục quarantine. Chỉ đưa tài liệu trở lại sau khi sửa từ nguồn đáng tin và chạy lại kiểm tra.

## Định dạng

Các file JSONL là UTF-8, mỗi dòng một JSON object. Giữ ID tài liệu khớp tên file không gồm `.md`, thư mục khớp `game_id`, và dùng dấu `/` trong đường dẫn metadata.
