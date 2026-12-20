# Phân loại và chuẩn bị truy vấn

`src/boardgame_rag/query/classifier.py` phân loại intent, game, phase và edition/expansion hint bằng luật heuristic. Đây là gợi ý ban đầu, chưa phải xác suất đã hiệu chuẩn hay bộ lọc retrieval. Chạy:

```powershell
.venv\Scripts\python.exe scripts\classify_query.py "Trong Catan, nếu hết đường thì sao?"
```

`rewriter.py` chuẩn hóa câu tiếng Việt rồi dịch sang tiếng Anh bằng một lần gọi LLM. Kết quả giữ riêng `original_query`, `normalized_query` và `translated_query`; câu dịch là đầu vào dự kiến cho retrieval trên corpus tiếng Anh. Prompt yêu cầu giữ nguyên tên game, lá bài, thành phần, hành động, điều kiện và sự mơ hồ, không tự trả lời luật.

## Chạy GGUF trực tiếp

Adapter `llama_cpp_adapter.py` nạp file GGUF trong tiến trình Python bằng `llama-cpp-python`; không cần cài Ollama hay đăng ký model. Đặt `Qwen3-4B-Q4_K_M.gguf` vào `models/` (thư mục này không được Git theo dõi). Đường dẫn, context và các tham số rewrite tập trung trong `src/boardgame_rag/config.py`.

Cài dependencies của project (mặc định CUDA cho Windows/NVIDIA):

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Với Windows + Python 3.12 + RTX 3070, cài wheel CUDA 12.4 dựng sẵn vào đúng virtual environment. File requirements pin bản có wheel Windows và cấm pip build source:

```powershell
.venv\Scripts\python.exe -m pip install --upgrade --no-cache-dir -r requirements.txt
.venv\Scripts\python.exe -c "import llama_cpp; print(llama_cpp.__file__); print('GPU offload:', llama_cpp.llama_supports_gpu_offload())"
```

The import path should point inside `.venv`; `GPU offload: True` confirms that the installed build exposes GPU acceleration.

Thông báo `Building wheel ... nmake not found` nghĩa là pip đã lấy source distribution thay vì wheel dựng sẵn. Wheel CUDA 12.4 có bản Windows; RTX 3070 được hỗ trợ. Nếu lệnh trên báo `No matching distribution found`, kiểm tra Python 64-bit 3.10–3.12 và quyền truy cập tới index; hướng dẫn chính thức liệt kê các wheel và cấu hình được hỗ trợ. Adapter tự bật offload nếu wheel hỗ trợ GPU, nếu không thì chạy CPU. `requirements.txt` là file dependency duy nhất, mặc định chọn wheel CUDA trên Windows/NVIDIA. Với máy CPU-only, sau khi cài file này có thể thay riêng llama wheel bằng lệnh: `.venv\Scripts\python.exe -m pip install --force-reinstall --no-deps --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu llama-cpp-python==0.3.37`. PyTorch có thể tiếp tục dùng CPU; nếu muốn bỏ CUDA PyTorch, cài bản CPU bằng `.venv\Scripts\python.exe -m pip install --force-reinstall torch --index-url https://download.pytorch.org/whl/cpu`.

### `WinError 0xc000001d` khi khởi tạo model

Đây là lỗi illegal instruction trong native runtime. Nhìn thấy GPU trong log hoặc `GPU offload: True` chỉ xác nhận build có backend GPU; chưa chứng minh model context khởi tạo được. Nếu đang dùng một wheel CUDA khác, hãy thử wheel Windows đã pin của project:

```powershell
.venv\Scripts\python.exe -m pip uninstall -y llama-cpp-python
.venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements.txt
.venv\Scripts\python.exe -c "import llama_cpp; print(llama_cpp.__version__); print(llama_cpp.__file__); print('GPU offload:', llama_cpp.llama_supports_gpu_offload())"
```

Nếu lỗi vẫn xảy ra, gửi phiên bản và đường dẫn package từ lệnh trên, tên CPU (`Get-CimInstance Win32_Processor | Select-Object -ExpandProperty Name`), cùng log đầy đủ. `0xc000001d` có thể phụ thuộc tập lệnh CPU hoặc native DLL của wheel; log nhận diện GPU một mình chưa xác định được nguyên nhân.

Để tách đường khởi tạo CPU khỏi CUDA, thử nạp cùng model với offload tắt và context nhỏ. Lệnh này chỉ kiểm tra khởi tạo model, không sinh câu trả lời:

```powershell
.venv\Scripts\python.exe -c "from llama_cpp import Llama; Llama(model_path='models/Qwen3-4B-Q4_K_M.gguf', n_ctx=512, n_gpu_layers=0, verbose=True); print('CPU model init OK')"
```

Nếu lệnh này cũng gặp `0xc000001d`, nhiều khả năng binary CPU dùng tập lệnh không được CPU hỗ trợ. Nếu chỉ lệnh GPU gặp lỗi, tập trung kiểm tra CUDA wheel/runtime. Thu thập phiên bản, đường dẫn, thông tin CPU/build/backend bằng:

```powershell
.venv\Scripts\python.exe -c "import llama_cpp; print(llama_cpp.__version__); print(llama_cpp.__file__); print(llama_cpp.llama_print_system_info().decode())"
Get-CimInstance Win32_Processor | Select-Object -ExpandProperty Name
```

Với i5-12400F, Intel công bố tập lệnh tới AVX2; dòng `AVX512=1` trong `llama_print_system_info()` mô tả build native chứ không khẳng định CPU có AVX-512. Nếu wheel 0.3.37 tiếp tục ném `0xc000001d`, thử wheel Windows CUDA có dynamic CPU backend từ fork JamePeng (bản `0.4.10` cung cấp backend variants để chọn tương thích lúc chạy):

```powershell
.venv\Scripts\python.exe -m pip uninstall -y llama-cpp-python
.venv\Scripts\python.exe -m pip install --no-cache-dir "https://github.com/JamePeng/llama-cpp-python/releases/download/v0.4.10-cu124-win-20261205/llama_cpp_python-0.4.10%2Bcu124-cp312-cp312-win_amd64.whl"
```

Đây là fork bên thứ ba, không phải wheel upstream abetlen. Nếu chưa muốn đổi wheel, chạy lệnh CPU-only phía trên trước để xác nhận lỗi có tái hiện khi CUDA offload tắt. Cu124 wheel dùng được với RTX 3070; cần NVIDIA driver hỗ trợ CUDA 12.x.

```powershell
.venv\Scripts\python.exe scripts\rewrite_query.py "Trong Catan, nếu hết đường thì sao?"
```

Lệnh in câu gốc, câu chuẩn hóa, câu dịch và thuật ngữ giữ lại/mơ hồ. Phần rewrite đã được tích hợp vào `scripts/answer_query.py` và `src/api/service.py` (dùng chung 1 instance `Qwen3-4B-Q4_K_M.gguf` với `QUERY_REWRITE_GPU_LAYERS = -1` để offload toàn bộ lên GPU, kèm fallback CPU nếu khởi tạo CUDA lỗi). Đánh giá định lượng toàn diện chất lượng rewrite vẫn đang tiếp tục hoàn thiện.
