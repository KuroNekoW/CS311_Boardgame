"""Run a local GGUF model directly with llama-cpp-python."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from ..config import (
    QUERY_REWRITE_CONTEXT_SIZE,
    QUERY_REWRITE_GPU_LAYERS,
    QUERY_REWRITE_MAX_OUTPUT_TOKENS,
    QUERY_REWRITE_MODEL_PATH,
    QUERY_REWRITE_TEMPERATURE,
)
from .rewriter import QUERY_REWRITE_SCHEMA

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.S | re.I)


class LlamaCppTextGenerationAdapter:
    """Load GGUF weights in-process; offload to GPU when the wheel supports it."""

    def __init__(self, model_path: Path = QUERY_REWRITE_MODEL_PATH) -> None:
        if not model_path.is_file():
            raise FileNotFoundError(
                f"GGUF model not found: {model_path}. Place the model at this path or update config.py."
            )
        try:
            from llama_cpp import Llama, llama_supports_gpu_offload
        except ImportError as exc:
            raise RuntimeError(
                "llama-cpp-python is not installed in this Python environment. "
                f"Install it with: {sys.executable} -m pip install "
                "-r requirements.txt (or see docs/QUERY_CLASSIFICATION.md)."
            ) from exc

        # In dynamic-backend llama-cpp-python builds (e.g. 0.4.x),
        # llama_supports_gpu_offload() can return False until Llama() loads
        # ggml-cuda.dll. Pass the configured layer count directly and verify
        # after init, falling back to CPU only if GPU init fails.
        try:
            self.model = Llama(
                model_path=str(model_path),
                n_ctx=QUERY_REWRITE_CONTEXT_SIZE,
                n_gpu_layers=QUERY_REWRITE_GPU_LAYERS,
                n_batch=512,
                verbose=False,
            )
        except Exception:
            if QUERY_REWRITE_GPU_LAYERS == 0:
                raise
            self.model = Llama(
                model_path=str(model_path),
                n_ctx=QUERY_REWRITE_CONTEXT_SIZE,
                n_gpu_layers=0,
                n_batch=512,
                verbose=False,
            )
        print(
            f"[LLM] Loaded {model_path.name} "
            f"(requested n_gpu_layers={QUERY_REWRITE_GPU_LAYERS}, "
            f"gpu_offload={llama_supports_gpu_offload()})"
        )

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str,
        max_output_tokens: int = QUERY_REWRITE_MAX_OUTPUT_TOKENS,
        temperature: float = QUERY_REWRITE_TEMPERATURE,
        response_schema: dict | None = None,
    ) -> str:
        del model  # The GGUF path is configured once.
        sys_prompt = system_prompt if "/no_think" in system_prompt else f"{system_prompt}\n/no_think"
        schema = response_schema or QUERY_REWRITE_SCHEMA
        last_content = ""
        for attempt in range(2):
            att_temp = temperature if attempt == 0 else 0.0
            att_user = (
                user_prompt
                if attempt == 0
                else f"{user_prompt}\n\nReturn ONLY one compact valid JSON object matching the required schema."
            )
            response = self.model.create_chat_completion(
                messages=[
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": att_user},
                ],
                response_format={
                    "type": "json_object",
                    "schema": schema,
                },
                temperature=att_temp,
                max_tokens=max_output_tokens,
            )
            raw_content = response["choices"][0]["message"].get("content")
            if not isinstance(raw_content, str):
                continue
            cleaned = _THINK_BLOCK_RE.sub("", raw_content).strip()
            last_content = cleaned
            try:
                json.loads(cleaned)
                return cleaned
            except json.JSONDecodeError:
                continue
        if not last_content:
            raise RuntimeError("llama-cpp-python response did not contain message content")
        return last_content
