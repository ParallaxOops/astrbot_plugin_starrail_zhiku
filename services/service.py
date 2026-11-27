"""Evidence lookup shared by AstrBot commands and tools."""

from __future__ import annotations

import html
import logging
import re
from dataclasses import asdict
from typing import Any
from urllib.parse import urlsplit

from .client import SiteClient, utc_now
from .errors import ParseError, SiteUnavailableError
from .models import HttpResponse, LinkMatch, ParsedPage
from .parser import SiteParser, normalize

LOGGER = logging.getLogger(__name__)
ROUTES = {
    "character": "/character",
    "lightcone": "/lightCone",
    "relic": "/relic",
    "enemy": "/monster",
    "item": "/item",
    "ranking": "/tierList",
    "achievement": "/achievement",
    "team": "/team",
    "term": "/term",
    "news": "/news",
}
DETAIL_KINDS = {"character", "lightcone", "relic", "enemy", "item"}
CHALLENGES = {
    "混沌回忆": "moc",
    "虚构叙事": "pure",
    "末日幻影": "apo",
    "异相仲裁": "arb",
}
CURRENT_NEWS = {"", "当前版本", "最新版本", "最新资讯"}


class LookupService:
    def __init__(self, client: SiteClient, parser: SiteParser | None = None) -> None:
        self.client = client
        self.parser = parser or SiteParser()

    async def lookup(self, kind: str, query: str = "") -> dict[str, Any]:
        query = query.strip()
        source_url = self.client.absolute_url(ROUTES.get(kind, "/"))
        if kind != "news" and (not query or len(query) > 120):
            return self._failure(query, source_url, "INVALID_QUERY", "请输入 1 至 120 字的关键词")
        try:
            if kind == "news":
                return await self._news(query)
            if kind == "challenge":
                return await self._challenge(query)
            if kind == "showcase":
                return await self._showcase(query)
            if kind == "ranking":
                page, response = await self._page("ranking", ROUTES["ranking"])
                return await self._result(query or "当前排行", page, response)
            if kind == "achievement" and self.client.config.api_enabled:
                try:
                    raw = await self.client.fetch_api_data("achievement.json", ttl=self.client.config.cache_ttl)
                    records = []
                    for group in raw if isinstance(raw, list) else []:
                        for item in group.get("l", []):
                            text = " ".join(str(item.get(k, "")) for k in ("n", "d", "m"))
                            if normalize(query) in normalize(text):
                                records.append({"name": item.get("n", ""), "condition": item.get("d", ""), "stellar_jade": item.get("j", ""), "category": group.get("n", "")})
                    if records:
                        page = ParsedPage(self.client.absolute_url("/achievement"), "成就图鉴", data={"records": records[:30], "kind": "achievement"})
                        return await self._result(query, page, HttpResponse(page.source_url, 200, "", retrieved_at=utc_now()))
                except SiteUnavailableError:
                    pass
            if kind == "team" or kind in DETAIL_KINDS:
                return await self._detail(kind, query)
            if kind in {"achievement", "term"}:
                page, response = await self._page(kind, ROUTES[kind], query)
                if not page.data.get("records"):
                    return self._failure(query, page.source_url)
                return await self._result(query, page, response)
            return self._failure(query, source_url, "INVALID_QUERY", "不支持的查询类型")
        except SiteUnavailableError as exc:
            return self._failure(query, exc.url or source_url, "SITE_UNAVAILABLE", str(exc))
        except Exception:
            LOGGER.exception("星穹智库查询失败，页面类型 %s", kind)
            return self._failure(query, source_url, "PARSE_ERROR", "星穹智库页面解析失败")

    async def _page(self, kind: str, path: str, query: str = "", *, ttl: int | None = None):
        url = self.client.absolute_url(path)
        response = await self.client.fetch(url, ttl=ttl)
        page = self.parser.parse(kind, response.url, response.text, query)
        if not page.data.get("text_excerpt"):
            raise ParseError("页面缺少正文")
        return page, response

    async def _detail(self, kind: str, query: str):
        index_kind = "character" if kind == "team" else kind
        path = ROUTES[index_kind]
        index, _ = await self._page("index", path)
        candidates = []
        for item in index.data.get("links", []):
            link = LinkMatch(**item)
            if self.client.same_origin(link.href) and re.fullmatch(
                re.escape(path) + r"/\d+/?", urlsplit(link.href).path
            ):
                candidates.append(link)
        matches = [link for link in candidates if normalize(query) in normalize(link.title)]
        exact = [
            link for link in matches
            if normalize(re.sub(r"^(?:(?:\d+\s*(?:★|件|形态)|\d+\.\d+(?:\.\d+)?)\s+)+", "", link.title))
            == normalize(query)
        ]
        matches = exact or matches
        if not matches:
            return self._failure(query, index.source_url)
        if len(matches) > 1:
            result = self._failure(query, index.source_url, "AMBIGUOUS", "找到多个匹配项，请指定完整名称")
            result["data"] = {"candidates": [asdict(link) for link in matches[:8]]}
            return result
        match = matches[0]
        detail_path = urlsplit(match.href).path
        if kind == "team":
            detail_path = detail_path.replace("/character/", "/team/", 1)
        if kind == "character" and self.client.config.api_enabled:
            try:
                api_page = await self._character_json_page(
                    detail_path.rsplit("/", 1)[-1], detail_path, query
                )
            except SiteUnavailableError:
                api_page = None
            if api_page is not None:
                page, response = api_page
                page.data["index_match"] = asdict(match)
                return await self._result(query, page, response)
        try:
            page, response = await self._page(kind, detail_path, query)
        except SiteUnavailableError as exc:
            if exc.status_code == 404:
                return self._failure(query, self.client.absolute_url(detail_path))
            raise
        if kind == "team" and not page.data.get("teams"):
            # Partial character names can match an exact name in the detail page.
            page = self.parser.parse(kind, response.url, response.text, match.title.split("★ ", 1)[-1])
            if not page.data.get("teams"):
                return self._failure(query, response.url)
        page.data["index_match"] = asdict(match)
        return await self._result(query, page, response)

    async def _showcase(self, query: str):
        uid = query.strip()
        if not re.fullmatch(r"\d{8,11}", uid):
            return self._failure(query, self.client.absolute_url("/show"), "INVALID_QUERY", "请输入 8 至 11 位 UID")
        url = self.client.absolute_url(f"/show/{uid}")
        response = await self.client.fetch(self.client.absolute_url("/api/show?uid=" + uid), ttl=300)
        import json
        data = json.loads(response.text)
        if not isinstance(data, dict) or not data.get("ok"):
            return self._failure(query, url, "NO_EVIDENCE", "未找到该 UID 的展柜资料")
        page = ParsedPage(url, "角色展柜查询", data={"uid": uid, **data})
        return await self._result(query, page, response)

    async def _character_json_page(self, character_id: str, detail_path: str, query: str):
        payload = await self.client.fetch_api_json(
            f"avatar/{character_id}.json", ttl=self.client.config.cache_ttl
        )
        info = payload.get("i") or {}
        skills = payload.get("s") or {}
        eidolons = payload.get("e") or []
        if not info or not skills:
            return None
        data: dict[str, Any] = {
            "kind": "character",
            "api_endpoint": self.client.api_url(f"avatar/{character_id}.json"),
            "element": info.get("p", ""),
            "path": info.get("c", ""),
            "description": self._clean_markup(info.get("d", "")),
            "skills": self._json_skills(skills),
            "trace_nodes": self._json_trace_nodes(skills.get("branch", [])),
            "eidolons": [
                {
                    "rank": index + 1,
                    "name": item.get("n", ""),
                    "description": self._clean_markup(item.get("d", "")),
                    "icon_id": item.get("i", ""),
                }
                for index, item in enumerate(eidolons)
            ],
            "materials": self._json_materials(payload),
            "links": [],
        }
        data["links"].extend(
            {"kind": "item", "title": item["name"], "href": self.client.absolute_url(f"/item/{item['id']}"), "count": item["count"]}
            for item in data["materials"]
            if item.get("id")
        )
        try:
            build = await self.client.fetch_api_json(
                f"build/{character_id}.json", ttl=self.client.config.cache_ttl
            )
        except SiteUnavailableError:
            build = {}
        for link in self._build_links(build):
            link["href"] = self.client.absolute_url(link["href"])
            data["links"].append(link)
        source_url = self.client.absolute_url(detail_path)
        response = HttpResponse(source_url, 200, "", retrieved_at=utc_now())
        page = ParsedPage(source_url, info.get("n", query), data=data)
        return page, response

    @classmethod
    def _json_skills(cls, skills: dict[str, Any]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for group_name in ("main", "other", "memo"):
            for group in skills.get(group_name, []) or []:
                actions = group.get("s") or []
                if not actions:
                    actions = [group]
                for action in actions:
                    raw = str(action.get("d", group.get("d", "")))
                    levels = [
                        {
                            "level": index + 1,
                            "description": cls._resolve_description(raw, values),
                            "parameters": values,
                        }
                        for index, values in enumerate(action.get("pl") or group.get("pl") or [])
                    ]
                    result.append(
                        {
                            "category": action.get("stt", group.get("stt", "")),
                            "name": action.get("n", group.get("n", "")),
                            "target": action.get("ett", group.get("ett", "")),
                            "description": cls._resolve_description(raw, (action.get("pl") or group.get("pl") or [[]])[-1]),
                            "raw_description": cls._clean_markup(raw),
                            "levels": levels,
                            "materials": cls._material_rows(group.get("it", [])),
                        }
                    )
        return result

    @classmethod
    def _json_trace_nodes(cls, branches: list[dict[str, Any]]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []

        def walk(node: dict[str, Any], branch: int, depth: int) -> None:
            raw = str(node.get("d", ""))
            result.append(
                {
                    "id": node.get("i"),
                    "name": node.get("n", ""),
                    "branch": branch,
                    "depth": depth,
                    "node_type": "major" if node.get("children") else "minor",
                    "description": cls._resolve_description(raw, (node.get("pl") or [[]])[-1]),
                    "raw_description": cls._clean_markup(raw),
                    "materials": cls._material_rows(node.get("it", [])),
                    "icon": node.get("ic", ""),
                }
            )
            for child in node.get("children", []) or []:
                walk(child, branch, depth + 1)

        for branch, root in enumerate(branches or [], 1):
            walk(root, branch, 0)
        return result

    @classmethod
    def _json_materials(cls, payload: dict[str, Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        growth = (payload.get("l") or {}).get("i") or []
        for row in growth:
            rows.extend(cls._material_rows([row]))
        for group in (payload.get("s") or {}).values():
            for item in group or []:
                rows.extend(cls._material_rows(item.get("it", [])))
                for action in item.get("s", []) or []:
                    rows.extend(cls._material_rows(action.get("it", [])))
        unique: dict[tuple[Any, str, Any], dict[str, Any]] = {}
        for row in rows:
            unique[(row.get("id"), row.get("name", ""), row.get("count"))] = row
        return list(unique.values())

    @staticmethod
    def _material_rows(groups: list[Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for group in groups or []:
            if isinstance(group, list):
                rows.extend(LookupService._material_rows(group))
            elif isinstance(group, dict):
                rows.append({"id": group.get("ic"), "name": group.get("n", ""), "count": group.get("nu", 0), "rarity": group.get("s")})
        return rows

    @staticmethod
    def _build_links(build: dict[str, Any]) -> list[dict[str, str]]:
        links: list[dict[str, str]] = []
        for row in build.get("cones", []) or []:
            for item in row.get("items", []) or []:
                if item.get("i"):
                    links.append({"kind": "lightcone", "title": item.get("n", ""), "href": f"/lightCone/{item['i']}"})
        for row in build.get("relics", []) or []:
            for item in row.get("items", []) or []:
                if item.get("i"):
                    links.append({"kind": "relic", "title": item.get("n", ""), "href": f"/relic/{item['i']}"})
        for team in build.get("teams", []) or []:
            for character_id in team.get("name", []) or []:
                links.append({"kind": "character", "title": str(character_id), "href": f"/character/{character_id}"})
        return links

    @staticmethod
    def _clean_markup(value: str) -> str:
        value = html.unescape(str(value)).replace("\\n", "\n")
        return re.sub(r"<[^>]+>", "", value).strip()

    @classmethod
    def _resolve_description(cls, value: str, parameters: list[Any]) -> str:
        raw = cls._clean_markup(value)

        def replace(match: re.Match[str]) -> str:
            index = int(match.group(1)) - 1
            if index < 0 or index >= len(parameters):
                return match.group(0)
            number = parameters[index]
            if isinstance(number, (int, float)):
                suffix = "%" if match.end() < len(raw) and raw[match.end()] == "%" else ""
                if suffix and abs(number) <= 10:
                    number *= 100
                return f"{number:g}"
            return str(number)

        return re.sub(r"#(\d+)\[[^\]]+\]", replace, raw)

    async def _challenge(self, query: str):
        mode = next(
            (mode for name, mode in CHALLENGES.items() if name in query or mode == query.casefold()),
            None,
        )
        if mode is None:
            return self._failure(query, self.client.absolute_url("/challenge/moc"), "INVALID_QUERY",
                                 "请输入混沌回忆、虚构叙事、末日幻影或异相仲裁")
        page, response = await self._page("challenge", f"/challenge/{mode}")
        if not page.data.get("challenge_links") and not page.data.get("sections"):
            return self._failure(query, response.url)
        return await self._result(query, page, response)

    async def _news(self, query: str):
        page, response = await self._page(
            "news", ROUTES["news"], "" if query in CURRENT_NEWS else query,
            ttl=self.client.config.news_cache_ttl,
        )
        if query not in CURRENT_NEWS and not page.data.get("news_items"):
            return self._failure(query, page.source_url)
        return await self._result(query or "当前版本", page, response)

    async def _result(self, query: str, page: ParsedPage, response: HttpResponse):
        try:
            home, home_response = await self._page("home", "/", ttl=self.client.config.news_cache_ttl)
            page.version = home.version
            page.site_updated_at = home.site_updated_at
            page.data["version_source_url"] = home.source_url
            page.data["version_retrieved_at"] = home_response.retrieved_at
            if not home.version or not home.site_updated_at:
                page.warnings.append("首页版本或更新时间未标注")
        except (SiteUnavailableError, ParseError):
            page.version = page.site_updated_at = ""
            page.warnings.append("首页版本信息暂不可用")
        return {
            "ok": True,
            "query": query,
            "version": page.version,
            "site_updated_at": page.site_updated_at,
            "retrieved_at": response.retrieved_at,
            "source_url": page.source_url,
            "source_title": page.source_title,
            "data": page.data,
            "warnings": page.warnings,
        }

    @staticmethod
    def _failure(
        query: str,
        source_url: str,
        status: str = "NO_EVIDENCE",
        message: str = "星穹智库未找到对应资料",
        warnings: list[str] | None = None,
    ) -> dict[str, Any]:
        return {
            "ok": False,
            "status": status,
            "message": message,
            "query": query,
            "version": "",
            "site_updated_at": "",
            "retrieved_at": utc_now(),
            "source_url": source_url,
            "warnings": warnings or [],
        }

    def clear_cache(self) -> int:
        return self.client.cache.clear()
