"""Async HTTP client with bounded concurrency, retries and persistent caching."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from typing import Self

import httpx

from .cache import JsonCache
from .errors import SiteUnavailableError
from .models import ClientConfig, HttpResponse

LOGGER = logging.getLogger(__name__)


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class SiteClient:
    """Fetch only public pages from the configured Star Rail knowledge site."""

    def __init__(self, config: ClientConfig, cache: JsonCache | None = None) -> None:
        self.config = config
        self.cache = cache or JsonCache(config.cache_dir)
        self._semaphore = asyncio.Semaphore(max(1, int(config.max_concurrency)))
        self._http: httpx.AsyncClient | None = None

    async def __aenter__(self) -> Self:
        await self.start()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.close()

    async def start(self) -> None:
        if self._http is None:
            self._http = httpx.AsyncClient(
                timeout=httpx.Timeout(self.config.request_timeout),
                follow_redirects=True,
                headers={
                    "User-Agent": self.config.user_agent,
                    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
                },
            )

    async def close(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    def absolute_url(self, path: str) -> str:
        return str(httpx.URL(self.config.site_base_url).join(path))

    def api_url(self, path: str) -> str:
        base = self.config.api_base_url.rstrip("/") + "/"
        return str(httpx.URL(base).join(path.lstrip("/")))

    async def fetch_api_json(self, path: str, *, ttl: int | None = None) -> dict:
        if not self.config.api_enabled:
            raise SiteUnavailableError("站点公开 JSON 数据已在配置中关闭")
        response = await self.fetch(self.api_url(path), ttl=ttl)
        try:
            payload = json.loads(response.text)
        except json.JSONDecodeError as exc:
            raise SiteUnavailableError(f"星穹智库 JSON 无法解析：{path}") from exc
        if not isinstance(payload, dict):
            raise SiteUnavailableError(f"星穹智库 JSON 格式异常：{path}")
        return payload

    async def fetch_api_data(self, path: str, *, ttl: int | None = None):
        response = await self.fetch(self.api_url(path), ttl=ttl)
        try:
            return json.loads(response.text)
        except json.JSONDecodeError as exc:
            raise SiteUnavailableError(f"星穹智库 JSON 无法解析：{path}") from exc

    async def fetch(self, url: str, *, ttl: int | None = None) -> HttpResponse:
        """Fetch a URL, first checking the disk cache and then retrying transient errors."""
        await self.start()
        cache_ttl = self.config.cache_ttl if ttl is None else ttl
        cached = self.cache.get(url)
        if cached is not None:
            return HttpResponse(
                url=url,
                status_code=int(cached.get("status_code", 200)),
                text=str(cached.get("text", "")),
                headers=dict(cached.get("headers", {})),
                from_cache=True,
                retrieved_at=str(cached.get("retrieved_at", utc_now())),
            )

        assert self._http is not None
        last_error: Exception | None = None
        async with self._semaphore:
            for attempt in range(3):
                try:
                    response = await self._http.get(url)
                    status = response.status_code
                    if status == 403:
                        raise SiteUnavailableError("星穹智库拒绝了公开页面请求（HTTP 403）", status, url)
                    if status == 429 or status >= 500:
                        if attempt < 2:
                            await asyncio.sleep(0.5 * (attempt + 1))
                            continue
                        raise SiteUnavailableError(f"星穹智库暂时不可用（HTTP {status}）", status, url)
                    if status >= 400:
                        raise SiteUnavailableError(f"星穹智库返回 HTTP {status}", status, url)
                    retrieved_at = utc_now()
                    body = response.text
                    self.cache.set(
                        url,
                        {
                            "status_code": status,
                            "text": body,
                            "headers": dict(response.headers),
                            "retrieved_at": retrieved_at,
                        },
                        cache_ttl,
                    )
                    return HttpResponse(
                        url=url,
                        status_code=status,
                        text=body,
                        headers=dict(response.headers),
                        retrieved_at=retrieved_at,
                    )
                except SiteUnavailableError:
                    raise
                except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPError) as exc:
                    last_error = exc
                    if attempt < 2:
                        await asyncio.sleep(0.5 * (attempt + 1))
                        continue
                    break
        LOGGER.warning("Star Rail site request failed: %s", url, exc_info=last_error)
        raise SiteUnavailableError("访问星穹智库超时或网络不可达", url=url) from last_error

    def same_origin(self, url: str) -> bool:
        return httpx.URL(url).host == httpx.URL(self.config.site_base_url).host
