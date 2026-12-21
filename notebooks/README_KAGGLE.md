# Hướng dẫn chạy Eval & Ablation Study trên Kaggle (100% Offline, Không Quota API!)

Gói cần dùng trong `colab_eval/`:
- `CS311_Boardgame_RAG_Eval_Kaggle.ipynb` — Notebook tối ưu cho **Kaggle Save & Run All (Commit)**, mặc định dùng **Cross-Family Local GPU Judge** (`Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf` trên **GPU 1**) chấm bài cho Chatbot **`Qwen3-4B-Q4_K_M.gguf`** trên **GPU 0**.
- `boardgame_corpus.zip` — Corpus luật 50 game (1.85 MB, 577 file).

## 4 bước chạy nền trên Kaggle (miễn phí 30h GPU/tuần, không cần API key)

1. **Tạo Private Dataset từ `boardgame_corpus.zip` (chỉ làm 1 lần):**
   - Vào [Kaggle Datasets](https://www.kaggle.com/datasets) → **New Dataset** → Upload file `colab_eval/boardgame_corpus.zip` → đặt tên (ví dụ `cs311-boardgame-corpus`) → để **Private** → **Create**.
   - *(Nếu bạn đã có dataset `cs311-boardgame-corpus` rồi thì bỏ qua bước này!)*
2. **Import notebook & gắn Dataset:**
   - Vào [Kaggle Code](https://www.kaggle.com/code) → **New Notebook** → menu **File → Import Notebook** → tải lên `colab_eval/CS311_Boardgame_RAG_Eval_Kaggle.ipynb`.
   - Thanh bên phải (**Input**) → **Add Input** → chọn dataset `cs311-boardgame-corpus`.
3. **Bật GPU & Internet (thanh bên phải — Settings):**
   - **Accelerator:** chọn **`GPU T4 x2`** *(khuyến nghị để chạy song song 2 GPU: Chatbot `Qwen3-4B` trên GPU 0 + Judge `Llama-3.1-8B` trên GPU 1; vẫn tự fallback chạy 1 GPU nếu chọn T4 đơn)*.
   - **Internet:** gạt **On** *(chỉ để clone repo, cài wheel và tải model GGUF từ Hugging Face; không gọi bất kỳ API trả phí/quota nào)*.
4. **Chạy nền — Đóng tab / tắt máy thoải mái:**
   - Bấm góc trên phải **Save Version** → chọn **Save & Run All (Commit)** → bấm **Save**.
   - **Xong!** Bạn có thể **đóng tab và tắt máy tính**. Ước tính khoảng **35–45 phút** cho trọn bộ **4 cấu hình × 100 câu** (không bị dừng giữa chừng vì hết quota!).
   - Chạy xong, vào phiên bản đó → mục **Output** tải về:
     - `cs311_eval_results.zip` (toàn bộ JSON kết quả 4 cấu hình + báo cáo Markdown).
     - `ablation_report.md` (bảng Markdown kèm cột `Errors` dán thẳng vào báo cáo CS311 + Top 8 ca *Error Analysis*).

> *Mẹo:* Không cần thêm **Kaggle Secrets** khi dùng mặc định `JUDGE_MODE = "local_judge"`. Chỉ khi bạn muốn chuyển sang chấm bằng API ngoài (`JUDGE_MODE = "gemini"` hoặc `"openai"`), hãy vào **Add-ons → Secrets** thêm `GEMINI_API_KEY` (hoặc `OPENAI_API_KEY`) và tích chọn đính kèm vào notebook. (Với Gemini 2.5, notebook đã tự tắt `thinkingBudget=0` để nhanh hơn.)
