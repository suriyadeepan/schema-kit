import time
from llama_index.core.llms import LLM, ChatMessage
from llama_index.core.prompts import BasePromptTemplate
from typing import Any, Dict, Iterable, List, Optional, Tuple, Sequence


def call_llm(prompt: BasePromptTemplate, llm: Optional[LLM] = None, max_try=5, sleep=10, **prompt_args)->str:
    last_error: Exception | None = None
    for try_idx in range(max_try):
        try:
            if llm is None:
                raise ValueError("An LLM instance is required")
            res = llm.predict(prompt, **prompt_args)
            return res
        except Exception as exc:
            last_error = exc
            if try_idx + 1 < max_try:
                time.sleep(sleep)
    raise RuntimeError("XiYan LLM prompt failed after retries") from last_error


def call_llm_message(messages: Sequence[ChatMessage], llm: Optional[LLM] = None, max_try=5, sleep=10, **kwargs)->str:
    last_error: Exception | None = None
    for try_idx in range(max_try):
        try:
            if llm is None:
                raise ValueError("An LLM instance is required")
            res = llm.chat(messages, **kwargs)
            return res.message.content
        except Exception as exc:
            last_error = exc
            if try_idx + 1 < max_try:
                time.sleep(sleep)
    raise RuntimeError("XiYan LLM message call failed after retries") from last_error
