# Changelog`r`n`r`n## 0.4.3`r`n`r`n- 固定站点地址、公开 JSON、超时、缓存和并发参数，移除对应 AstrBot 配置项。

## 0.4.2

- Added equipment-state rules for relic speed, combat-ready panels and skill-level constraints.
- Removed the temporary character base-stat field so calculation stays in the knowledge workflow.

## 0.4.1

- Simplified the foundation-knowledge interface.
- Added `/sr基础知识` commands for listing, viewing and editing Markdown modules.

## 0.4.0

- Added Bilibili-derived foundation modules for action value, extra turns, attributes and resistance, status effects, turn phases and effect probability.
- Expanded the editable foundation modules and added a local command interface for updating them.

## 0.3.0

- Added editable foundation-knowledge modules and the `sr_basics_lookup` LLM tool.
- Added automatic knowledge context to site lookup tool results.

## 0.2.0

- Added versioned public JSON support for interactive character data.
- Added complete character skill, trace-node, eidolon, material and link extraction.
- JSON lookups no longer check `version.json` or append a resource-version query parameter.
- Kept SSR HTML parsing as a fallback when JSON access is disabled or unavailable.
- Added project-level packaging, pytest and Ruff configuration.

## 0.1.0

- Added public-page lookups for characters, light cones, relics, enemies, achievements, teams, challenges, terms, news and site search.
- Added AstrBot LLM tools, chat commands, caching, retries and offline fixtures.

