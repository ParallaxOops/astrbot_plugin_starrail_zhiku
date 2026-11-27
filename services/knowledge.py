"""Editable foundation-knowledge modules for evidence-aware answers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class KnowledgeModule:
    module_id: str
    title: str
    keywords: tuple[str, ...]
    content: str
    file_name: str


class KnowledgeCatalog:
    """Load small, editable Markdown modules and select relevant ones."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path(__file__).resolve().parents[1] / "knowledge"
        self._modules: dict[str, KnowledgeModule] | None = None

    def modules(self) -> list[KnowledgeModule]:
        if self._modules is None:
            self._modules = self._load()
        return list(self._modules.values())

    def get(self, module_id: str) -> KnowledgeModule | None:
        if self._modules is None:
            self._modules = self._load()
        return self._modules.get(module_id)

    def update(self, module_id: str, content: str) -> KnowledgeModule:
        """Persist one editable module and refresh the in-memory catalog."""
        module = self.get(module_id)
        if module is None:
            raise KeyError(module_id)
        cleaned = content.strip()
        if not cleaned:
            raise ValueError("知识内容不能为空")
        path = (self.root / module.file_name).resolve()
        root = self.root.resolve()
        if root not in path.parents:
            raise ValueError("知识文件路径无效")
        path.write_text(cleaned + "\n", encoding="utf-8")
        updated = KnowledgeModule(
            module_id=module.module_id,
            title=module.title,
            keywords=module.keywords,
            content=cleaned,
            file_name=module.file_name,
        )
        self._modules[module_id] = updated
        return updated

    def list_items(self) -> list[tuple[str, str]]:
        return [(module.module_id, module.title) for module in self.modules()]

    def select(self, query: str, module_id: str = "auto") -> list[KnowledgeModule]:
        modules = self.modules()
        if module_id and module_id != "auto":
            selected = self.get(module_id)
            return [selected] if selected else []
        query_lower = query.casefold()
        scored = []
        for module in modules:
            score = sum(1 for keyword in module.keywords if keyword.casefold() in query_lower)
            if score:
                scored.append((score, module))
        scored.sort(key=lambda item: (-item[0], item[1].module_id))
        if scored:
            return [module for _, module in scored[:3]]
        fallback = [self.get("character_trace"), self.get("lore_basics")]
        return [module for module in fallback if module is not None]

    def context(self, query: str, module_id: str = "auto") -> dict[str, Any]:
        selected = self.select(query, module_id)
        return {
            "available": bool(selected),
            "query": query,
            "selected_modules": [
                {
                    "id": module.module_id,
                    "title": module.title,
                    "content": module.content,
                }
                for module in selected
            ],
            "instruction": (
                "先应用这些基础知识判断问题口径，再读取站点 JSON 证据。"
                "基础知识用于解释概念，不替代角色或玩法页面的具体数值。"
                "若基础知识与站点事实冲突，保留冲突并说明具体差异。"
            ),
        }

    def _load(self) -> dict[str, KnowledgeModule]:
        index_path = self.root / "index.json"
        try:
            metadata = json.loads(index_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        modules: dict[str, KnowledgeModule] = {}
        for item in metadata.get("modules", []):
            module_id = str(item.get("id", ""))
            file_name = str(item.get("file", ""))
            if not module_id or not file_name:
                continue
            path = self.root / file_name
            try:
                content = path.read_text(encoding="utf-8").strip()
            except OSError:
                continue
            modules[module_id] = KnowledgeModule(
                module_id=module_id,
                title=str(item.get("title", module_id)),
                keywords=tuple(str(keyword) for keyword in item.get("keywords", [])),
                content=content,
                file_name=file_name,
            )
        return modules
