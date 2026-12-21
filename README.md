# Board Game Rules RAG

Dự án đồ án môn học xây dựng chatbot RAG hỏi đáp luật board game và hỗ trợ phân tích tình huống gây tranh cãi. Mục tiêu là trả lời dựa trên tài liệu có dẫn nguồn, phân biệt luật chính thức, FAQ/ruling và diễn giải cộng đồng, đồng thời nêu rõ edition/expansion khi dữ liệu có thông tin.

## Tình trạng

- Corpus đã chuẩn hóa cho 50 game, gồm 571 tài liệu hoạt động; 3 tài liệu được cách ly trong `data/processed/quarantine/`.
- Đã có ingestion bundle, trích xuất cấu trúc luật (7.689 section), chunking (8.159 chunk), classifier truy vấn và bước chuẩn hóa/dịch truy vấn Việt → Anh.
- Query rewriter và answer generator mặc định dùng `models/Qwen3-4B-Q4_K_M.gguf` qua `llama-cpp-python` với GPU offload toàn bộ (`n_gpu_layers=-1`).
- Retrieval dùng `BAAI/bge-base-en-v1.5` (768 chiều) trên Qdrant kết hợp BM25/RRF và cross-encoder rerank (`BAAI/bge-reranker-base`, giới hạn top 20 candidate sau RRF); context assembly có citation và budget mặc định `7_000` ký tự.
- Đã có **API backend FastAPI** (`src/api/`) dùng chung 1 instance GGUF cho rewrite + answer, kèm đo `timings_ms` từng bước, và **giao diện web Next.js + Tailwind CSS** (`frontend/`) hỗ trợ lọc game/edition/expansion, xem nguồn trích dẫn và gửi feedback.
- Đã tích hợp bộ **100 câu Golden Eval** (`data/eval/eval_dataset.jsonl`), pipeline đánh giá 4 metric và hoàn tất **Ablation Study 4 cấu hình × 100 câu** trên Kaggle GPU (`docs/EVAL_REPORT.md`, `rag_hybrid_rerank` đạt #1 trên cả 3 thước đo Correctness với `Game Match = 1.000` và `0/400` lỗi runtime).

## Cấu trúc

```text
src/
  api/               FastAPI backend (/health, /games, /chat, /sources, /feedback)
  boardgame_rag/     Logic RAG, cấu hình và hợp đồng dữ liệu
    config.py        Đường dẫn và tham số mặc định tập trung
    structure/       Trích xuất section luật
    chunking/        Tạo retrieval chunks
    query/           Phân loại, chuẩn hóa và dịch truy vấn
    embedding/       Tạo vector embedding cho chunk và query
    retrieval/       Qdrant + BM25 + RRF + cross-encoder rerank
    context/         Chọn chunk, gắn citation và dựng context có giới hạn
    generation/      Prompt, schema và sinh câu trả lời có citation
    evaluation/      Crawl Q&A forum, bộ 4 metric và runner đánh giá RAG
frontend/            Giao diện chat Next.js (TypeScript + Tailwind CSS)
scripts/             CLI wrappers mỏng
tests/               Unit & API tests (pytest)
data/processed/      Corpus chuẩn hóa và artifact đã sinh (bị Git bỏ qua)
data/eval/           Golden eval dataset và kết quả đánh giá
Qdrant               Chỉ vector và payload ID/filter; Docker volume riêng
docs/                Roadmap, schema và hướng dẫn
models/              GGUF cục bộ (bị Git bỏ qua)
```

## Chạy ứng dụng Web (FastAPI + Next.js)

Đảm bảo Qdrant đang chạy và đã index chunk, sau đó mở 2 terminal tại thư mục gốc:

**Terminal 1 — Backend FastAPI:**

```powershell
docker compose up -d qdrant
$env:PYTHONPATH = "src"
.venv\Scripts\python.exe -m uvicorn api.app:app --reload --port 8000
```

Tài liệu API tương tác có tại `http://localhost:8000/docs`.

**Terminal 2 — Frontend Next.js:**

```powershell
cd frontend
npm install
npm run dev
```

Mở `http://localhost:3000`. Nếu backend chạy ở địa chỉ khác, copy `frontend\.env.local.example` thành `frontend\.env.local` và chỉnh `NEXT_PUBLIC_API_URL`.

## Chạy các bước CLI & Indexing

Từ thư mục gốc, dùng Python trong virtual environment:

```powershell
.venv\Scripts\python.exe scripts\extract_structure.py
.venv\Scripts\python.exe scripts\chunk_sections.py
.venv\Scripts\python.exe scripts\classify_query.py "Trong Catan, nếu hết đường thì sao?"
```

Khởi động Qdrant, cài dependency và index các chunk (embedding ghi vào Qdrant; text gốc nằm ở `chunks.jsonl`):

```powershell
docker compose up -d qdrant
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\embed_chunks.py
```

Lần đầu chạy sẽ tải model từ Hugging Face. Chunker dùng tokenizer BGE với mục tiêu 480 token (dưới giới hạn 512 token). Dùng `--recreate` khi muốn xóa và dựng lại collection.

Chạy toàn bộ pipeline truy vấn qua CLI:

```powershell
.venv\Scripts\python.exe scripts\rewrite_query.py "Trong Catan, nếu hết đường thì sao?"
.venv\Scripts\python.exe scripts\assemble_context.py "Can I build a road through an opponent's settlement?" --game-id catan --limit 2
.venv\Scripts\python.exe scripts\answer_query.py "Trong Catan, tôi có thể xây đường xuyên qua khu định cư đối thủ không?"
```

`requirements.txt` mặc định chọn wheel CUDA cho Windows có NVIDIA. Máy chỉ có CPU có thể thay wheel `llama-cpp-python` theo hướng dẫn tại [`docs/QUERY_CLASSIFICATION.md`](docs/QUERY_CLASSIFICATION.md). Xem thêm roadmap tại [`docs/PROJECT_TODO.md`](docs/PROJECT_TODO.md), kiến trúc tại [`docs/PROJECT_STRUCTURE.md`](docs/PROJECT_STRUCTURE.md), [`docs/RETRIEVAL.md`](docs/RETRIEVAL.md), [`docs/CONTEXT_ASSEMBLY.md`](docs/CONTEXT_ASSEMBLY.md) và [`docs/ANSWER_GENERATION.md`](docs/ANSWER_GENERATION.md).

## Dữ liệu và nguồn

Corpus hiện chủ yếu đến từ nguồn tham khảo thứ cấp (`www.ultraboardgames.com`); tính chính thức và quyền tái phân phối chưa được xác minh (`rights_status: pending_review`). Khi tài liệu không đủ để xác định edition hoặc ruling, hệ thống cần nêu rõ giới hạn thay vì tự kết luận. Xem [`docs/SOURCE_POLICY.md`](docs/SOURCE_POLICY.md) và [`docs/DATA_SCHEMA.md`](docs/DATA_SCHEMA.md).

## Đánh giá hệ thống (Evaluation)

Đã tích hợp bộ **100 câu Golden Eval** (`data/eval/eval_dataset.jsonl`) từ Board & Card Games Stack Exchange và pipeline chấm 4 metric (`Answer Correctness`, `Verdict Accuracy`, `Faithfulness`, `Game Context Match Rate`). Xem chi tiết cách chạy sanity-check và **Ablation Study** trong [`docs/EVALUATION.md`](docs/EVALUATION.md), báo cáo kết quả đầy đủ tại [`docs/EVAL_REPORT.md`](docs/EVAL_REPORT.md), dữ liệu tổng hợp tại `data/eval/eval_consolidated.json`, và notebook tái lập trên Kaggle GPU tại [`notebooks/CS311_Boardgame_RAG_Eval_Kaggle.ipynb`](notebooks/CS311_Boardgame_RAG_Eval_Kaggle.ipynb):

```powershell
.venv\Scripts\python.exe -m pytest -v
.venv\Scripts\python.exe scripts\run_eval.py --mode rag --system-name rag_hybrid_rerank --judge local
```
