import json

from langchain_ollama import ChatOllama
from pydantic import BaseModel, ValidationError

from agent import config


class LLMOutputError(Exception):
    """The model returned invalid structured output twice."""


def get_llm():
    # reasoning=False turns off qwen3's long "thinking" output; temperature 0 makes runs repeatable.
    return ChatOllama(model=config.OLLAMA_MODEL, base_url=config.OLLAMA_BASE_URL, temperature=0,
                      reasoning=False, num_ctx=8192)


def ask[T: BaseModel](llm, schema: type[T], prompt: str) -> T:
    """Ask for JSON matching `schema`. Ollama constrains the output to the schema; pydantic validates it.
    On a validation error the model gets one retry with the error message."""
    structured = llm.bind(format=schema.model_json_schema())
    message = prompt
    for attempt in (1, 2):
        content = structured.invoke(message).content
        try:
            return schema.model_validate_json(content)
        except ValidationError as e:
            if attempt == 2:
                raise LLMOutputError(f"{schema.__name__}: {e}") from e
            message = (f"{prompt}\n\nYour previous answer was invalid:\n{content}\n\nErrors:\n{e}\n"
                       f"Answer again with JSON matching this schema:\n{json.dumps(schema.model_json_schema())}")
