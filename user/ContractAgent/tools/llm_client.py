"""
统一的LLM客户端封装
- 支持 DeepSeek(OpenAI 兼容) 与 OpenAI 基础能力
- 超时、重试、简单日志
- 优先使用 langchain_openai.ChatOpenAI；若不可用则使用HTTP直连(OpenAI兼容API)

环境变量优先级：
- LLM_PROVIDER: deepseek | openai
- DEEPSEEK_API_KEY / OPENAI_API_KEY
- LLM_BASE_URL: 自定义OpenAI兼容网关(DeepSeek默认 https://api.deepseek.com/v1)
"""

import os
import time
import json
import logging
from typing import Any, Dict, List, Optional

from urllib import request as urlrequest
from urllib.error import URLError, HTTPError

logger = logging.getLogger(__name__)

# 硬编码默认配置（按用户要求）
DEFAULT_PROVIDER = "deepseek"
DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"
# 注意：以下为示例密钥，按用户要求硬编码。生产环境请改为环境变量或密钥管理服务。
DEFAULT_API_KEY = "sk-99063917082b4d09b95beba95bffe82f"
DEFAULT_TEMPERATURE = 0.7
DEFAULT_MAX_TOKENS = 4096


def _get_env(key: str, default: Optional[str] = None) -> Optional[str]:
    try:
        return os.getenv(key, default)
    except Exception:
        return default


class LLMClient:
    def __init__(
        self,
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: int = 60,
        max_retries: int = 2,
        temperature: float = DEFAULT_TEMPERATURE,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        log_prompts: bool = False,
        prefer_http: bool = True,
    ) -> None:
        self.provider = (provider or _get_env("LLM_PROVIDER") or DEFAULT_PROVIDER).lower()

        # 选择默认配置
        if self.provider == "deepseek":
            self.base_url = base_url or _get_env("LLM_BASE_URL") or DEFAULT_BASE_URL
            self.api_key = api_key or _get_env("DEEPSEEK_API_KEY") or DEFAULT_API_KEY
            self.model = model or _get_env("LLM_MODEL") or DEFAULT_MODEL
        else:
            self.base_url = base_url or _get_env("LLM_BASE_URL")  # OpenAI官方无需自定义base_url
            self.api_key = api_key or _get_env("OPENAI_API_KEY") or DEFAULT_API_KEY
            self.model = model or _get_env("LLM_MODEL") or "gpt-4o-mini"

        self.timeout = timeout
        self.max_retries = max_retries
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.log_prompts = log_prompts

        # 同步到环境变量（与用户示例保持一致）
        try:
            os.environ["DEEPSEEK_API_KEY"] = self.api_key or ""
            # OpenAI兼容模式需要设置OPENAI_API_KEY
            os.environ["OPENAI_API_KEY"] = os.getenv("DEEPSEEK_API_KEY", self.api_key or "")
        except Exception:
            pass

        # 初始化可选的 LangChain 客户端（可强制走HTTP直连）
        self._lc_client = None
        if not prefer_http:
            try:
                from langchain_openai import ChatOpenAI  # type: ignore

                self._lc_client = ChatOpenAI(
                    base_url=self.base_url,
                    model=self.model,
                    api_key=self.api_key,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    timeout=self.timeout,
                )
                logger.info("LLMClient: 使用 langchain_openai.ChatOpenAI")
            except Exception:
                logger.info("LLMClient: 未检测到 langchain_openai，将使用HTTP直连模式")

    def _http_post(self, url: str, headers: Dict[str, str], payload: Dict[str, Any]) -> Dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        req = urlrequest.Request(url, data=data, headers=headers, method="POST")
        try:
            with urlrequest.urlopen(req, timeout=self.timeout) as resp:
                resp_data = resp.read().decode("utf-8")
                return json.loads(resp_data)
        except HTTPError as e:
            err_body = e.read().decode("utf-8") if e.fp else str(e)
            raise RuntimeError(f"HTTP {e.code}: {err_body}")
        except URLError as e:
            raise RuntimeError(f"Network error: {e}")

    def chat(
        self,
        messages: List[Dict[str, str]],
        stream: bool = False,
        extra_params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """发送聊天请求。
        messages: [{"role": "system|user|assistant", "content": "..."}, ...]
        返回: { success, content, raw, usage, error }
        """
        if self.log_prompts:
            try:
                logger.info("LLM prompt: %s", json.dumps(messages, ensure_ascii=False))
            except Exception:
                logger.info("LLM prompt (unserializable)")

        last_error: Optional[str] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                if self._lc_client is not None:
                    # LangChain 调用
                    if stream:
                        # 简化返回：将流结果聚合
                        chunks: List[str] = []
                        for event in self._lc_client.stream(  # type: ignore
                            messages,
                            temperature=self.temperature,
                            max_tokens=self.max_tokens,
                            **(extra_params or {}),
                        ):
                            if hasattr(event, "content") and event.content:
                                chunks.append(str(event.content))
                        content = "".join(chunks)
                        return {"success": True, "content": content, "raw": None, "usage": None, "error": None}
                    else:
                        resp = self._lc_client.invoke(  # type: ignore
                            messages,
                            temperature=self.temperature,
                            max_tokens=self.max_tokens,
                            **(extra_params or {}),
                        )
                        content = getattr(resp, "content", None) or ""
                        return {"success": True, "content": content, "raw": resp, "usage": None, "error": None}

                # HTTP 直连(OpenAI 兼容)调用
                if not self.api_key:
                    raise RuntimeError("API Key 未配置。请设置 DEEPSEEK_API_KEY 或 OPENAI_API_KEY")

                url = (self.base_url.rstrip("/") + "/chat/completions") if self.base_url else "https://api.openai.com/v1/chat/completions"
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                }
                payload: Dict[str, Any] = {
                    "model": self.model,
                    "messages": messages,
                    "temperature": self.temperature,
                    "max_tokens": self.max_tokens,
                }
                if extra_params:
                    payload.update(extra_params)

                resp_json = self._http_post(url, headers, payload)
                choices = resp_json.get("choices") or []
                content = ""
                if choices:
                    content = choices[0].get("message", {}).get("content", "")
                usage = resp_json.get("usage")
                return {"success": True, "content": content, "raw": resp_json, "usage": usage, "error": None}

            except Exception as e:
                last_error = str(e)
                logger.warning("LLM 调用失败，第 %s/%s 次重试: %s", attempt, self.max_retries, last_error)
                if attempt < self.max_retries:
                    time.sleep(min(2 ** attempt, 8))

        return {"success": False, "content": "", "raw": None, "usage": None, "error": last_error or "unknown error"}


    def chat_stream(self, messages: List[Dict[str, str]], extra_params: Optional[Dict[str, Any]] = None):
        """生成式流式输出，逐段yield文本。若不支持流式则一次性返回完整内容。"""
        # 优先使用 LangChain 的 stream
        # if self._lc_client is not None:
        #     try:
        #         chunk_count = 0
        #         max_chunks = 2000  # 防止无限循环
                
        #         for event in self._lc_client.stream(  # type: ignore
        #             messages,
        #             temperature=self.temperature,
        #             max_tokens=self.max_tokens,
        #             **(extra_params or {}),
        #         ):
        #             chunk_count += 1
        #             if chunk_count > max_chunks:
        #                 logger.warning("LLM 流式输出超过最大块数限制，停止输出")
        #                 break
                        
        #             chunk = getattr(event, "content", None)
        #             if chunk:
        #                 yield str(chunk)
        #         return
        #     except Exception as e:
        #         logger.warning("LLM 流式输出失败，降级为非流式: %s", e)

        # HTTP 直连(OpenAI兼容)的真实流式：逐行读取SSE并yield内容
        try:
            if not self.api_key:
                raise RuntimeError("sk-99063917082b4d09b95beba95bffe82f")

            url = (self.base_url.rstrip("/") + "/chat/completions") if self.base_url else "https://api.openai.com/v1/chat/completions"
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            }
            payload: Dict[str, Any] = {
                "model": self.model,
                "messages": messages,
                "temperature": self.temperature,
                "max_tokens": self.max_tokens,
                "stream": True,
            }
            if extra_params:
                payload.update(extra_params)

            data = json.dumps(payload).encode("utf-8")
            req = urlrequest.Request(url, data=data, headers=headers, method="POST")
            with urlrequest.urlopen(req, timeout=self.timeout) as resp:
                # 按行读取SSE: 每行以 "data: ..." 形式
                while True:
                    line_bytes = resp.readline()
                    if not line_bytes:
                        break
                    try:
                        line = line_bytes.decode("utf-8").strip()
                    except Exception:
                        continue
                    if not line:
                        continue
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        if data_str == "[DONE]":
                            break
                        continue
                    try:
                        event = json.loads(data_str)
                    except Exception:
                        continue
                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    # OpenAI样式
                    chunk = delta.get("content")
                    if chunk:
                        yield str(chunk)
                    else:
                        # 某些兼容服务可能使用 message->content 累积
                        message_obj = choices[0].get("message") or {}
                        chunk2 = message_obj.get("content")
                        if chunk2:
                            yield str(chunk2)
                return
        except Exception as e:
            logger.warning("HTTP 流式失败，降级为非流式: %s", e)

        # 最后降级为非流式：一次性生成后分块yield
        # try:
        #     resp = self.chat(messages, stream=False, extra_params=extra_params)
        #     if resp.get("success") and resp.get("content"):
        #         content = str(resp.get("content"))
        #         chunk_size = 100
        #         for i in range(0, len(content), chunk_size):
        #             yield content[i:i + chunk_size]
        # except Exception as e:
        #     logger.error("LLM 非流式输出也失败: %s", e)
        #     yield f"[错误] LLM调用失败: {str(e)}"


def build_chat_messages(system_prompt: str, user_prompt: str, history: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, str]]:
    messages: List[Dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": user_prompt})
    return messages


