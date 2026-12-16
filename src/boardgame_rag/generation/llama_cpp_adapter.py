"""Text-generation adapter using the project's local GGUF model."""

from ..query.llama_cpp_adapter import LlamaCppTextGenerationAdapter


class LocalAnswerAdapter(LlamaCppTextGenerationAdapter):
    """Reuse the configured local Qwen GGUF runtime for answer generation."""

    def generate(self, **kwargs: object) -> str:
        from ..config import ANSWER_GENERATION_MAX_OUTPUT_TOKENS, ANSWER_GENERATION_TEMPERATURE

        kwargs.setdefault("max_output_tokens", ANSWER_GENERATION_MAX_OUTPUT_TOKENS)
        kwargs.setdefault("temperature", ANSWER_GENERATION_TEMPERATURE)
        return super().generate(**kwargs)  # type: ignore[arg-type]
