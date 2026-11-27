"""Data structures shared by the client, parser and plugin entry point."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class ClientConfig:
    """Runtime settings exposed by AstrBot's plugin configuration page."""

    site_base_url: str = "https://sr.appfeng.com/"
    api_base_url: str = "https://sr.appfeng.com/json/"
    api_enabled: bool = True
    request_timeout: float = 15.0
    cache_ttl: int = 3600
    news_cache_ttl: int = 300
    max_concurrency: int = 3
    user_agent: str = "astrbot_plugin_starrail_zhiku/0.3.0"
    enable_commands: bool = True
    enable_llm_tools: bool = True
    enable_basics_knowledge: bool = True
    cache_dir: Path = Path("data/plugin_data/astrbot_plugin_starrail_zhiku")


@dataclass(slots=True)
class HttpResponse:
    url: str
    status_code: int
    text: str
    headers: dict[str, str] = field(default_factory=dict)
    from_cache: bool = False
    retrieved_at: str = ""


@dataclass(slots=True)
class ParsedPage:
    source_url: str
    source_title: str
    version: str = ""
    site_updated_at: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class LinkMatch:
    title: str
    href: str
    context: str = ""
