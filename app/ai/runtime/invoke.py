"""Minimal structured LangChain invocation with bounded diagnostics."""
import json
import logging
import re
import time
from typing import TypeVar

from langchain_core.messages import HumanMessage
from pydantic import BaseModel, ValidationError

from app.ai.models.registry import resolve_model
from app.ai.prompts.loader import load_prompt

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
_PARSE_ERRORS = (ValidationError, ValueError, TypeError)


class AIServiceError(Exception):
    pass


def _structured_chain(model, schema: type[T], method: str, strict: bool):
    kwargs: dict = {"method": method}
    if method != "json_mode":
        kwargs["strict"] = strict
    return model.with_structured_output(schema, **kwargs)


def _strip_json_fences(text: str) -> str:
    """模型常把 JSON 包在 ```json 里；strict json_schema 解析器不会替你剥。"""
    text = (text or "").strip().lstrip("\ufeff")
    if text.startswith("```"):
        text = re.sub(r"^```\s*[A-Za-z0-9_-]*\s*", "", text)
        if text.endswith("```"):
            text = text[:-3]
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        text = text[start:end + 1]
    return text.strip()


def _parse_json(content, schema: type[T]) -> T:
    if not isinstance(content, str):
        if isinstance(content, list):
            content = "".join(
                str(part.get("text", "")) for part in content if isinstance(part, dict)
            )
        else:
            content = str(content)
    return schema.model_validate(json.loads(_strip_json_fences(content)))


def _candidate_methods(resolved) -> list[str]:
    """配置方式优先；解析失败时退到 function_calling / json_mode。"""
    methods = [resolved.structured_method]
    if "tools" in resolved.capabilities and "function_calling" not in methods:
        methods.append("function_calling")
    if "json_mode" not in methods:
        methods.append("json_mode")
    return methods


def _structured_with_fallback(resolved, messages, schema: type[T], strict: bool = True) -> T:
    last_exc: Exception | None = None
    for method in _candidate_methods(resolved):
        try:
            result = _structured_chain(resolved.chat, schema, method, strict=strict).invoke(messages)
            if result is None:
                raise ValueError("模型未返回结构化结果")
            return schema.model_validate(result)
        except _PARSE_ERRORS as exc:
            last_exc = exc
            logger.info(
                "structured method %s failed: model=%s err=%s",
                method, resolved.alias, type(exc).__name__,
            )
    try:
        return _parse_json(resolved.chat.invoke(messages).content, schema)
    except _PARSE_ERRORS as exc:
        raise (last_exc or exc) from exc


async def _astructured_with_fallback(resolved, messages, schema: type[T], strict: bool = True) -> T:
    last_exc: Exception | None = None
    for method in _candidate_methods(resolved):
        try:
            result = await _structured_chain(
                resolved.chat, schema, method, strict=strict
            ).ainvoke(messages)
            if result is None:
                raise ValueError("模型未返回结构化结果")
            return schema.model_validate(result)
        except _PARSE_ERRORS as exc:
            last_exc = exc
            logger.info(
                "async structured method %s failed: model=%s err=%s",
                method, resolved.alias, type(exc).__name__,
            )
    try:
        output = await resolved.chat.ainvoke(messages)
        return _parse_json(output.content, schema)
    except _PARSE_ERRORS as exc:
        raise (last_exc or exc) from exc


def invoke_structured(
    *,
    feature: str | None = None,
    model_name: str | None = None,
    prompt_id: str,
    schema: type[T],
    input_text: str,
    variables: dict[str, str],
    timeout: float | None = None,
    extra_body: dict | None = None,
) -> T:
    started = time.monotonic()
    resolved = resolve_model(feature, model_name, timeout=timeout, extra_body=extra_body)
    prompt = load_prompt(prompt_id, **variables)
    messages = prompt.format_messages(input_text=input_text)
    try:
        return _structured_with_fallback(resolved, messages, schema)
    except (ValidationError, ValueError, TypeError) as exc:
        logger.warning("AI output validation failed: model=%s prompt=%s err=%s",
                       resolved.alias, prompt_id, type(exc).__name__, exc_info=True)
        raise AIServiceError("模型返回格式无效") from exc
    except Exception as exc:
        logger.warning("AI call failed: model=%s prompt=%s elapsed_ms=%d err=%s",
                       resolved.alias, prompt_id, int((time.monotonic() - started) * 1000),
                       type(exc).__name__, exc_info=True)
        raise AIServiceError("模型服务暂不可用") from exc


def invoke_ai_import(
    *,
    feature: str | None = None,
    model_name: str | None = None,
    prompt_id: str,
    schema: type[T],
    input_text: str,
    image_urls: list[str],
    variables: dict[str, str],
) -> dict:
    """一次导入调用：文字 + 可选多张图片 → schema 约束下的 dict。"""
    started = time.monotonic()
    resolved = resolve_model(feature, model_name)
    prompt = load_prompt(prompt_id, **variables)
    messages = prompt.format_messages(input_text=input_text or "请从这些图片里识别运动记录。")
    if image_urls:
        content = [{"type": "text", "text": input_text or "请从这些图片里识别运动记录。"}]
        content += [{"type": "image_url", "image_url": {"url": url}} for url in image_urls]
        messages[-1] = HumanMessage(content=content)
    try:
        result = _structured_with_fallback(resolved, messages, schema)
        return result.model_dump(mode="json")
    except AIServiceError:
        raise
    except (ValidationError, ValueError, TypeError) as exc:
        logger.warning("AI import output validation failed: model=%s prompt=%s err=%s",
                       resolved.alias, prompt_id, type(exc).__name__, exc_info=True)
        raise AIServiceError("模型返回格式无效") from exc
    except Exception as exc:
        logger.warning("AI import call failed: model=%s prompt=%s elapsed_ms=%d",
                       resolved.alias, prompt_id, int((time.monotonic() - started) * 1000))
        raise AIServiceError("模型服务暂不可用") from exc


async def ainvoke_structured(
    *,
    feature: str | None = None,
    model_name: str | None = None,
    prompt_id: str,
    schema: type[T],
    input_text: str,
    variables: dict[str, str],
    strict: bool = True,
) -> T:
    """异步结构化调用（Agent 斜杠解析等异步链路使用），语义与同步版一致。"""
    started = time.monotonic()
    resolved = resolve_model(feature, model_name)
    prompt = load_prompt(prompt_id, **variables)
    messages = prompt.format_messages(input_text=input_text)
    try:
        return await _astructured_with_fallback(resolved, messages, schema, strict=strict)
    except AIServiceError:
        raise
    except (ValidationError, ValueError, TypeError) as exc:
        logger.warning("AI async output validation failed: model=%s prompt=%s err=%s",
                       resolved.alias, prompt_id, type(exc).__name__, exc_info=True)
        raise AIServiceError("模型返回格式无效") from exc
    except Exception as exc:
        logger.warning("AI async call failed: model=%s prompt=%s elapsed_ms=%d",
                       resolved.alias, prompt_id, int((time.monotonic() - started) * 1000))
        raise AIServiceError("模型服务暂不可用") from exc
