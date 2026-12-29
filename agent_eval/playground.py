"""One explicitly confirmed prompt to a model fixed at workbench startup."""
import os
import re
import secrets
from threading import Lock

from . import models
from .inputs import InputError
from .selectors import text

OFFLINE = {"enabled": False, "model": "", "protocol": "", "host": ""}
_FIELDS = {"confirm", "prompt", "system", "temperature", "top_p", "max_tokens"}


class Playground:
    def __init__(self, lang="zh"):
        model = os.getenv("EVAL_MODEL_NAME")
        key = os.getenv("EVAL_MODEL_KEY") or None
        protocol = os.getenv("EVAL_MODEL_PROTOCOL") or "openai"
        self._options = dict(endpoint=os.getenv("EVAL_MODEL_URL"), model=model, api_key=key,
                             protocol=protocol, timeout=60)
        try:
            url = models._model_url(**self._options, max_tokens=256)
            host = f"[{url.hostname}]" if ":" in url.hostname else url.hostname
            if url.port is not None:
                host += f":{url.port}"
            if (not re.fullmatch(r"[a-z0-9._:-]+", url.hostname) or "://" in model
                    or key and (key in model or key.lower() in host)):
                raise ValueError
        except ValueError:
            raise InputError(
                "Set EVAL_MODEL_URL (full POST URL, HTTPS outside loopback) and a public EVAL_MODEL_NAME. "
                "Check EVAL_MODEL_PROTOCOL and EVAL_MODEL_KEY, or omit --playground for offline replay."
                if lang == "en" else
                "请设置 EVAL_MODEL_URL（完整 POST 地址，非回环须用 HTTPS）和可公开的 EVAL_MODEL_NAME，"
                "检查 EVAL_MODEL_PROTOCOL 与 EVAL_MODEL_KEY，或移除 --playground 离线回放。"
            ) from None
        self.info = dict(enabled=True, model=model, protocol=protocol, host=host)
        # A page opened before a restart must reconfirm the current destination.
        self.session = secrets.token_urlsafe(24)
        self._busy = Lock()

    def send(self, data, en):
        if not isinstance(data, dict) or data.keys() - _FIELDS or data.get("confirm") is not True:
            return 400, {"error": "Confirm one prompt. Model settings are fixed at startup." if en else
                          "请确认发送单条提示词，模型连接配置仅可在启动时设置。"}
        prompt, system = data.get("prompt"), data.get("system", "")
        if not text(prompt) or len(prompt) > 4096 or not isinstance(system, str) or len(system) > 2048:
            return 400, {"error": "Enter a prompt (1-4096 characters) and optional system text (up to 2048)." if en else
                          "请输入非空提示词（最多 4096 字符），可选系统提示词最多 2048 字符。"}
        limit = data.get("max_tokens", 256)
        if type(limit) is not int or not 1 <= limit <= 512:
            return 400, {"error": "Set max_tokens to an integer from 1 to 512." if en else
                          "max_tokens 须为 1 到 512 的整数。"}
        if any(name in data and data[name] is None for name in ("temperature", "top_p")):
            return 400, {"error": "Use numbers or omit temperature and top_p." if en else
                          "temperature 与 top_p 须为数值，未设置时请省略该字段。"}
        messages = [{"role": "user", "content": prompt}]
        if system.strip():
            messages.insert(0, {"role": "system", "content": system})
        if not self._busy.acquire(blocking=False):
            return 429, {"error": "Wait for the active request to finish." if en else "请等待当前请求结束。"}
        try:
            reply = models.chat(messages, **self._options, max_tokens=limit,
                                temperature=data.get("temperature"), top_p=data.get("top_p"))
            key = self._options["api_key"]
            if self._options["endpoint"] in reply["text"] or key and key in reply["text"]:
                return 502, {"error": "Reply withheld. Check the provider for sensitive data." if en else
                              "已拦截含敏感配置的回复，请检查模型服务。"}
            return 200, {"text": reply["text"], "usage": reply["usage"]}
        except Exception as exc:
            code = models.model_error_code(exc)
            if code == "configuration":
                return 400, {"error": "Check temperature and top_p. Anthropic accepts only one." if en else
                              "请检查 temperature 和 top_p，Anthropic 只能设置其中一项。"}
            return 502, {"error": f"Model call failed ({code}). Check settings and usage before retrying." if en else
                          f"模型调用失败（{code}），请核对配置与用量后再决定是否重试。"}
        finally:
            self._busy.release()
