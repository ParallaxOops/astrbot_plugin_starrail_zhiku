"""HTML parser for the public SSR pages of sr.appfeng.com.

The site is rendered as ordinary HTML, so the parser intentionally relies on
semantic headings, links and visible text instead of private JavaScript state.
When a selector changes, the result contains a warning and the raw evidence
that was still available.
"""

from __future__ import annotations

import html as html_lib
import re
from dataclasses import asdict
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from .models import LinkMatch, ParsedPage

_SPACE_RE = re.compile(r"\s+")
_VERSION_RE = re.compile(r"(?:版本|数据版本|V)\s*[:：]?\s*(\d+\.\d+(?:\.\d+)?)", re.IGNORECASE)
_INDEX_VERSION_RE = re.compile(r"版本\s*(?:所有\s*)?(\d+\.\d+(?:\.\d+)?)", re.IGNORECASE)
_DATE_RE = re.compile(r"(?:数据更新|更新时间|更新于)\s*[:：]?\s*(\d{4}-\d{2}-\d{2})")


def clean_text(value: str) -> str:
    return _SPACE_RE.sub(" ", html_lib.unescape(value)).strip()


def normalize(value: str) -> str:
    return clean_text(value).casefold().replace("•", "·")


class SiteParser:
    """Parse one page into conservative, evidence-backed dictionaries."""

    def parse(self, kind: str, url: str, source: str, query: str = "") -> ParsedPage:
        soup = BeautifulSoup(source, "lxml")
        title = clean_text(soup.title.get_text(" ", strip=True)) if soup.title else ""
        source_title = re.sub(r"\s*[-|｜]\s*星穹智库.*$", "", title).strip() or kind
        main = soup.find("main") or soup.body or soup
        text = clean_text(main.get_text(" ", strip=True))
        metadata_text = clean_text(soup.get_text(" ", strip=True))
        lines = self._lines(main)
        version_match = _VERSION_RE.search(metadata_text)
        if version_match is None:
            version_match = _INDEX_VERSION_RE.search(metadata_text)
        version = version_match.group(1) if version_match else ""
        date_match = _DATE_RE.search(metadata_text)
        warnings: list[str] = []
        if not title:
            warnings.append("页面没有 title，来源标题可能不完整")
        if not text:
            warnings.append("页面没有可见文本，无法提取结构化证据")

        links = self._links(main, url)
        data: dict[str, object] = {
            "kind": kind,
            "headings": [clean_text(tag.get_text(" ", strip=True)) for tag in soup.find_all(["h1", "h2", "h3", "h4"]) if clean_text(tag.get_text(" ", strip=True))][:80],
            "links": [asdict(match) for match in links] if kind in {"index", "search"} else [],
            "text_excerpt": text[:1200],
        }
        if query:
            matches = self.find_matches(links, lines, query)
            data["matches"] = [asdict(match) for match in matches[:12]]
            if kind == "achievement":
                category = main.select_one("h2.hx")
                data["records"] = [
                    {
                        "name": self._text(row.select_one(".ar__n")),
                        "category": self._text(category),
                        "condition": self._text(row.select_one(".ar__d")),
                        "stellar_jade": self._text(row.select_one(".ar__j b")),
                    }
                    for row in main.select(".ar")
                    if normalize(query) in normalize(self._text(row))
                ][:12]
            if kind == "term":
                data["records"] = [
                    {
                        "name": self._text(row.select_one(".ti__n")),
                        "definition": self._text(row.select_one(".ti__d")),
                    }
                    for row in main.select(".ti")
                    if normalize(query) in normalize(self._text(row))
                ][:12]
            if kind in {"achievement", "term"} and not main.select_one(".ar, .ti"):
                data["records"] = self._line_records(lines, query)
            if kind == "team":
                data["teams"] = self._team_records(main, query)
            if not matches and not data.get("records") and not data.get("teams"):
                warnings.append("页面中没有找到与关键词相符的可见证据")

        if kind in {"character", "lightcone", "relic", "enemy", "challenge"}:
            data["sections"] = self._sections(main)
        if kind in {"character", "lightcone", "relic", "enemy"}:
            data["fields"] = self._labelled_lines(lines)
        if kind == "character":
            tags = main.select(".ahero__t .chip")
            if len(tags) >= 2:
                data["element"] = self._text(tags[0])
                data["path"] = self._text(tags[1])
        if kind == "news":
            data["news_items"] = [
                {
                    "title": self._text(item.select_one("h3")),
                    "summary": self._text(item.select_one("p")),
                    "published_at": self._text(item.select_one(".news__meta .num")),
                    "source_url": urljoin(url, item["href"]),
                }
                for item in main.select(".news__i[href]")
                if not query or normalize(query) in normalize(self._text(item))
            ][:12]
        if kind == "challenge":
            data["challenge_links"] = [
                {"title": match.title, "source_url": match.href}
                for match in links
                if urlsplit(match.href).path.startswith("/monster/")
            ][:30]
            data["data_as_of"] = (re.search(r"数据截至\s*(\d{4}-\d{2}-\d{2})", text) or [None, ""])[1]

        return ParsedPage(
            source_url=url,
            source_title=source_title,
            version=version,
            site_updated_at=date_match.group(1) if date_match else "",
            data=data,
            warnings=warnings,
        )

    def find_matches(self, links: list[LinkMatch], lines: list[str], query: str) -> list[LinkMatch]:
        needle = normalize(query)
        if not needle:
            return []
        found: list[LinkMatch] = []
        seen: set[tuple[str, str]] = set()
        title_matches: list[LinkMatch] = []
        for link in links:
            if needle in normalize(link.title) or needle in normalize(link.context):
                key = (link.title, link.href)
                if key not in seen:
                    if needle in normalize(link.title):
                        title_matches.append(link)
                    else:
                        found.append(link)
                    seen.add(key)
        if title_matches:
            found = title_matches
        for line in lines:
            if needle in normalize(line) and not any(needle in normalize(item.title) for item in found):
                found.append(LinkMatch(title=line[:160], href="", context=line[:500]))
        return found

    @staticmethod
    def _text(tag) -> str:
        return clean_text(tag.get_text(" ", strip=True)) if tag else ""

    @staticmethod
    def _lines(soup) -> list[str]:
        raw = soup.get_text("\n", strip=True)
        return [clean_text(line) for line in raw.splitlines() if clean_text(line)]

    @staticmethod
    def _links(soup: BeautifulSoup, page_url: str) -> list[LinkMatch]:
        links: list[LinkMatch] = []
        seen: set[tuple[str, str]] = set()
        for anchor in soup.find_all("a", href=True):
            title = clean_text(anchor.get_text(" ", strip=True))
            if not title:
                continue
            href = urljoin(page_url, str(anchor["href"]))
            context = title
            key = (title, href)
            if key not in seen:
                links.append(LinkMatch(title=title, href=href, context=context[:500]))
                seen.add(key)
        return links

    @staticmethod
    def _sections(soup: BeautifulSoup) -> dict[str, str]:
        sections: dict[str, str] = {}
        for heading in soup.find_all("h2")[:16]:
            name = clean_text(heading.get_text(" ", strip=True))
            if not name:
                continue
            parent = heading.find_parent("section") or heading.parent
            content = clean_text(parent.get_text(" ", strip=True)) if parent else name
            if parent and parent.name != "section" and parent is soup:
                siblings = []
                for sibling in heading.find_next_siblings():
                    if sibling.name in {"h1", "h2"}:
                        break
                    siblings.append(SiteParser._text(sibling))
                content = " ".join(siblings)
            sections[name] = content[:3200 if "技能" in name else 1600]
        return sections

    @staticmethod
    def _labelled_lines(lines: list[str]) -> dict[str, str]:
        labels = ("属性", "命途", "稀有", "弱点", "掉落", "攻击", "生命", "防御", "速度", "介绍")
        selected = [line for line in lines if any(label in line for label in labels)][:24]
        return {f"field_{index}": line for index, line in enumerate(selected)}

    @staticmethod
    def _line_records(lines: list[str], query: str) -> list[dict[str, str]]:
        needle = normalize(query)
        records: list[dict[str, str]] = []
        for index, line in enumerate(lines):
            if needle not in normalize(line):
                continue
            context = " ".join(lines[index : min(index + 5, len(lines))])
            records.append({"name_or_match": line, "evidence": context[:1000]})
        return records[:50]

    @staticmethod
    def _team_records(main, query: str) -> list[dict]:
        records = []
        for team in main.select(".pdt"):
            slots = [
                [link["title"] for link in group.select("a[title]")]
                for group in team.select(".tline .tgrp")
            ]
            if not slots or not any(normalize(query) in normalize(name) for slot in slots for name in slot):
                continue
            header = SiteParser._text(team.select_one(".pdt__h"))
            row = {"members_by_slot": slots, "evidence": header}
            for key, pattern in {
                "rank": r"第\s*(\d+)\s*位",
                "usage_rate": r"使用率\s*([\d.]+%)",
                "e0_cycles": r"0\s*命\s*([\d.]+)\s*回合",
                "e1_plus_cycles": r"1\s*命\+\s*([\d.]+)\s*回合",
            }.items():
                match = re.search(pattern, header)
                if match:
                    row[key] = match[1]
            records.append(row)
        if records:
            return records[:12]
        lines = SiteParser._lines(main)
        needle = normalize(query)
        fallback = []
        for index, line in enumerate(lines):
            if needle not in normalize(line):
                continue
            window = " ".join(lines[max(0, index - 2) : min(index + 8, len(lines))])
            fallback.append({"character": line, "evidence": window[:1200]})
        return fallback[:12]
