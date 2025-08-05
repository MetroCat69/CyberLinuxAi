# llm.py
import os
from typing import TypeVar, List
from logging import Logger

from langchain_openai import ChatOpenAI
from langchain_core.language_models import BaseLanguageModel
from langchain_core.messages import BaseMessage
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def get_llm(temperature: float, model: str) -> BaseLanguageModel:
    api_key = os.getenv("OPENAI_API_KEY")
    if api_key is None:
        raise RuntimeError("OPENAI_API_KEY is missing")
    return ChatOpenAI(
        model=model,
        temperature=temperature,
        api_key=api_key,  # type: ignore
    )


def call_llm(llm: BaseLanguageModel, messages: List[BaseMessage], logger: Logger):
    try:
        logger.info("Calling LLM for raw string output.")
        response = llm.invoke(messages)
        logger.info(f"Raw LLM response: {response}")
        return response
    except Exception as e:
        logger.error(
            f"LLM call failed: {e}, messages: {messages} with llm {llm.to_json()}"
        )
        raise
