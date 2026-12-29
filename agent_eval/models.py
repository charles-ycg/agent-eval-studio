"""One opt-in, text-only model request. No discovery, retries or redirects."""

import re
from contextlib import closing
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from ipaddress import ip_address
from threading import TIMEOUT_MAX
from time import monotonic_ns
from urllib.parse import urlsplit

from .inputs import compact_json, loads
from .selectors import text

_LIMIT = 1024 * 1024
# Most compatible servers still expect max_tokens.
_MAX_COMPLETION_HOSTS = {"api.openai.com", "api.moonshot.cn", "api.moonshot.ai", "api.minimax.cn", "api.minimax.io"}


def _failure(error, code):
    # Keep the original exception type and message for existing SDK callers.
    error.model_error = code
    return error


def model_error_code(exc):
    """Return a safe diagnostic without copying provider messages into traces."""
    code = getattr(exc, "model_error", None)
    if type(code) is str and (code in ("network", "timeout", "configuration", "invalid_response",
                                       "response_too_large", "truncated") or re.fullmatch(r"http_[1-5][0-9]{2}", code)):
        return code
    return "unknown"


def _visible_ascii(value):
    return isinstance(value, str) and re.fullmatch(r"[!-~]+", value) is not None


def _endpoint(endpoint, suffix, *, local_http=False):
    try:
        if not _visible_ascii(endpoint):
            raise ValueError
        url = urlsplit(endpoint)
        host, port = url.hostname, url.port
        if (not host or url.username is not None or "#" in endpoint or "\\" in endpoint
                or "%" in url.netloc or port == 0 or not url.path.rstrip("/").endswith(suffix)
                or url.query and not re.fullmatch(r"api-version=[\w.-]+", url.query)):
            raise ValueError
        if url.scheme != "https" and not (
            local_http and url.scheme == "http" and (host == "localhost" or ip_address(host).is_loopback)
        ):
            raise ValueError
        return url
    except ValueError:
        raise ValueError("请提供无凭据的完整接口地址，裁判和非回环模型须用 HTTPS") from None


def _post(connection, url, payload, headers, timeout, label):
    host = url.hostname
    if url.scheme == "http" and host == "localhost":
        host = "127.0.0.1"  # Never resolve a cleartext destination via DNS.
    if ":" in host and url.port is None:
        host = f"[{host}]"  # http.client otherwise treats the last IPv6 segment as a port.
    path = url.path + ("?" + url.query if url.query else "")
    try:
        body = compact_json(payload).encode()
        with closing(connection(host, url.port, timeout=timeout)) as conn:
            conn.request("POST", path, body, {"Content-Type": "application/json", **headers})
            with closing(conn.getresponse()) as response:
                status = response.status
                if status == 200:
                    raw = response.read(_LIMIT + 1)
    except Exception as exc:
        if isinstance(exc, TimeoutError):
            code = "timeout"
        elif isinstance(exc, OSError):
            code = "network"
        elif isinstance(exc, HTTPException):
            code = "invalid_response"
        else:
            code = "unknown"
        raise _failure(RuntimeError(label + "请求失败"), code) from None
    if status != 200:
        code = f"http_{int(status)}" if isinstance(status, int) and 100 <= status < 600 else "invalid_response"
        raise _failure(RuntimeError(label + "请求失败"), code)
    if len(raw) > _LIMIT:
        raise _failure(ValueError(label + "响应过大"), "response_too_large")
    return raw


def _request(protocol, host, messages, model, api_key, max_tokens):
    if (not isinstance(messages, list) or not messages
            or any(not isinstance(m, dict) or m.keys() != {"role", "content"}
                   or m["role"] not in ("system", "user", "assistant") or not text(m["content"])
                   for m in messages)):
        raise ValueError("messages 须为仅含 role 和非空文本 content 的消息数组")
    system = messages[0]["content"] if messages[0]["role"] == "system" else None
    turns = messages[1:] if system else messages
    if not turns or turns[0]["role"] != "user" or any(m["role"] == "system" for m in turns):
        raise ValueError("仅首条可为 system，随后须从 user 开始")

    if protocol in ("openai", "responses"):
        headers = {"Authorization": "Bearer " + api_key} if api_key else {}
        if protocol == "responses":
            history = [dict(m, phase="final_answer") if m["role"] == "assistant" else m for m in messages]
            return {"model": model, "input": history, "max_output_tokens": max_tokens, "store": False}, headers
        limit = "max_completion_tokens" if host in _MAX_COMPLETION_HOSTS else "max_tokens"
        return {"model": model, "messages": messages, limit: max_tokens}, headers
    if protocol == "anthropic":
        headers = {"anthropic-version": "2023-06-01"}
        if api_key:
            headers["x-api-key"] = api_key
        payload = {"model": model, "messages": turns, "max_tokens": max_tokens}
        if system:
            payload["system"] = system
        return payload, headers

    contents = [{"role": "model" if m["role"] == "assistant" else "user",
                 "parts": [{"text": m["content"]}]} for m in turns]
    payload = {"contents": contents, "generationConfig": {"maxOutputTokens": max_tokens}}
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    return payload, {"x-goog-api-key": api_key} if api_key else {}


def _openai_content(result):
    """Validate the final message before interpreting its text as an answer or verdict."""
    if "base_resp" in result:
        status = result["base_resp"].get("status_code")
        if type(status) is not int or status != 0:
            raise ValueError
    choice = result["choices"][0]
    if choice.get("finish_reason") in ("length", "model_context_window_exceeded"):
        raise _failure(ValueError(), "truncated")
    message = choice["message"]
    if (result.get("error") is not None or choice.get("error") is not None
            or result.get("object") == "chat.completion.chunk" or choice.get("delta") is not None
            or choice.get("finish_reason") != "stop"
            or message.get("role", "assistant") != "assistant" or message.get("refusal")
            or message.get("tool_calls") or message.get("function_call") is not None):
        raise ValueError
    return message["content"]


def _response_text(result):
    """Accept a single final assistant answer. A progress update can also contain text."""
    if result["status"] == "incomplete" and (result.get("incomplete_details") or {}).get("reason") == "max_output_tokens":
        raise _failure(ValueError(), "truncated")
    if (result.get("object", "response") != "response" or result["status"] != "completed"
            or result.get("incomplete_details") is not None):
        raise ValueError
    answer = None
    for item in result["output"]:
        if item["type"] == "reasoning":
            if "status" in item and item["status"] != "completed":
                raise ValueError
            continue
        if (item["type"] != "message" or item["role"] != "assistant" or item["status"] != "completed"
                or item.get("phase") not in (None, "final_answer", "commentary") or answer is not None
                or any(part["type"] != "output_text" for part in item["content"])):
            raise ValueError
        if item.get("phase") != "commentary":
            answer = "".join(part["text"] for part in item["content"])
    if not answer:
        raise ValueError
    return answer


def _reply(protocol, result):
    counts = result.get("usage")
    if protocol == "openai":
        answer = _openai_content(result)
        fields = (("prompt_tokens",), ("completion_tokens",))
    elif result.get("error") is not None:
        raise ValueError
    elif protocol == "responses":
        answer = _response_text(result)
        fields = (("input_tokens",), ("output_tokens",))
    elif protocol == "anthropic":
        if result.get("stop_reason") in ("max_tokens", "model_context_window_exceeded"):
            raise _failure(ValueError(), "truncated")
        if (result.get("type", "message") != "message"
                or result.get("stop_reason") not in ("end_turn", "stop_sequence")
                or result.get("role", "assistant") != "assistant"
                or any(p["type"] not in ("text", "thinking", "redacted_thinking") for p in result["content"])):
            raise ValueError
        answer = "".join(p["text"] for p in result["content"] if p["type"] == "text")
        fields = (("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"),
                  ("output_tokens",))
    else:
        candidate = result["candidates"][0]
        if candidate.get("finishReason") == "MAX_TOKENS":
            raise _failure(ValueError(), "truncated")
        content = candidate["content"]
        if (candidate.get("finishReason") != "STOP" or content.get("role", "model") != "model"
                or (result.get("promptFeedback") or {}).get("blockReason") is not None):
            raise ValueError
        answer = "".join(p["text"] for p in content["parts"] if p.get("thought", False) is False)
        counts = result.get("usageMetadata")
        fields = (("promptTokenCount",), ("candidatesTokenCount", "thoughtsTokenCount"))

    # Some local servers put a single tagged reasoning prefix in the answer field.
    answer = re.sub(r"^\s*<(think|thinking)>.*?</\1>\s*", "", answer, flags=re.I | re.S)
    if not text(answer) or re.search(r"</?think(?:ing)?\b", answer, re.I):
        raise ValueError
    usage = {}
    if counts is not None:
        for name, (primary, *extra) in zip(("input_tokens", "output_tokens"), fields):
            if counts.get(primary) is not None:
                values = [counts[primary]] + [counts[k] for k in extra if counts.get(k) is not None]
                if any(type(n) is not int or n < 0 for n in values) or sum(values) >= 2**63:
                    raise ValueError
                usage[name] = sum(values)
    return answer, usage


def _model_url(endpoint, model, api_key, protocol, timeout, max_tokens, temperature=None, top_p=None):
    if (not text(model) or model != model.strip() or not model.isprintable()
            or protocol not in ("openai", "responses", "anthropic", "gemini")
            or type(timeout) not in (int, float) or not 0 < timeout <= TIMEOUT_MAX
            or type(max_tokens) is not int or max_tokens < 1
            or api_key is not None and not _visible_ascii(api_key)):
        raise ValueError("模型配置无效，请检查 protocol、model、api_key、timeout 和 max_tokens")
    if temperature is not None and (type(temperature) not in (int, float)
                                    or not 0 <= temperature <= (1 if protocol == "anthropic" else 2)):
        raise ValueError("temperature 须在 0 到 2 之间，Anthropic 上限为 1")
    if top_p is not None and (type(top_p) not in (int, float) or not 0 < top_p <= 1):
        raise ValueError("top_p 须大于 0 且不超过 1")
    if protocol == "anthropic" and temperature is not None and top_p is not None:
        raise ValueError("Anthropic 不能同时设置 temperature 和 top_p")
    suffix = {"openai": "/chat/completions", "responses": "/responses", "anthropic": "/messages",
              "gemini": f"/models/{model}:generateContent"}[protocol]
    return _endpoint(endpoint, suffix, local_http=True)


def chat(messages, *, endpoint, model, api_key=None, protocol="openai", timeout=60, max_tokens=256,
         temperature=None, top_p=None):
    """POST text messages to one complete URL and return text and observed usage.

    Supply an optional leading system instruction, then user/assistant messages.
    Protocols are openai, responses, anthropic and gemini. Only loopback may use HTTP.
    Omit sampling options unless the selected model supports them.
    """
    try:
        url = _model_url(endpoint, model, api_key, protocol, timeout, max_tokens, temperature, top_p)
        payload, headers = _request(protocol, url.hostname, messages, model, api_key, max_tokens)
        options = payload["generationConfig"] if protocol == "gemini" else payload
        if temperature is not None:
            options["temperature"] = temperature
        if top_p is not None:
            options["topP" if protocol == "gemini" else "top_p"] = top_p
    except ValueError as exc:
        exc.model_error = "configuration"
        raise
    start = monotonic_ns()
    conn = HTTPSConnection if url.scheme == "https" else HTTPConnection
    raw = _post(conn, url, payload, headers, timeout, "模型")
    elapsed = (monotonic_ns() - start) // 1_000_000
    try:
        answer, usage = _reply(protocol, loads(raw))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError) as exc:
        code = "truncated" if model_error_code(exc) == "truncated" else "invalid_response"
        raise _failure(ValueError("模型未返回有效的最终文本或用量"), code) from None
    return {"text": answer, "usage": {"model_calls": 1, "duration_ms": elapsed, **usage}}
