# Quy trình ingestion tài liệu

`scripts/ingest_corpus.py` nhập một bundle cục bộ đã có nội dung Markdown và metadata schema v1 vào corpus đang hoạt động. Script không crawl web và không sửa bundle nguồn. Mỗi URL phải được thu thập/kiểm tra trước và nguồn phải được ghi rõ.

## Tạo bundle

```text
my-source-bundle/
├── manifest.jsonl
├── games_metadata.jsonl
└── docs/
    └── azul/
        └── azul__publisher-faq.md
```

Trong bundle, `manifest.jsonl.file_path` tính tương đối từ thư mục bundle, ví dụ `docs/azul/azul__publisher-faq.md`. `games_metadata.jsonl` chứa record schema v1 cho game mới hoặc metadata game cần cập nhật; có thể là file rỗng nếu chỉ thêm tài liệu cho game đã biết. Mỗi tài liệu phải có front matter khớp `doc_id`, `game_id`, `game_name`, `doc_type`, `title`, `source_url`, theo sau là nội dung Markdown. Các trường nguồn chưa biết phải ghi null; không suy đoán edition hay ngày. Có thể bỏ các trường tính được (`content_hash`, `char_count`, `word_count`, `heading_count`); importer sẽ tính lại.

Ví dụ record trong manifest:

```json
{"schema_version":1,"doc_id":"azul__publisher-faq","game_id":"azul","game_name":"Azul","doc_type":"faq_errata","title":"Azul Publisher FAQ","language":"en","source_url":"https://publisher.example/azul/faq","source_name":"Publisher","source_tier":"publisher_official","rights_status":"pending_review","file_path":"docs/azul/azul__publisher-faq.md","discovered_via":"manual","edition":null,"expansion_id":null,"published_at":null,"retrieved_at":null,"section":null,"page":null}
```

## Chạy lệnh

Từ repository root, preview không ghi file:

```powershell
.venv\Scripts\python.exe scripts\ingest_corpus.py --source data\incoming
```

Áp dụng bundle:

```powershell
.venv\Scripts\python.exe scripts\ingest_corpus.py --source data\incoming --apply
```

Script không ghi đè khi `doc_id` đã tồn tại và nội dung/metadata đổi. Xem diff trước, rồi dùng `--replace-changed` để lưu phiên bản cũ trong `data/processed/history/` trước khi cập nhật. Metadata game đổi cần `--update-game-metadata`; nội dung trùng giữa các ID cần được kiểm tra và cho phép tường minh bằng `--allow-duplicate-content`. Muốn nhập lại ID đang cách ly, sửa/xác minh trước rồi dùng `--restore-excluded`.

## Tính idempotent và log

Chạy lại cùng bundle sẽ nhận diện tài liệu không đổi và không ghi lại nội dung. Mỗi lần áp dụng ghi các thao tác, hash cũ/mới, URL nguồn và thời điểm vào `data/processed/ingestion_log.jsonl`; batch bị từ chối cũng được log khi chạy với `--apply`. Tài liệu mới được sao chép vào `data/processed/docs/<game_id>/`; file bundle gốc không bị di chuyển hay xóa. Xem `DATA_SCHEMA.md` về manifest hoạt động và quarantine.
