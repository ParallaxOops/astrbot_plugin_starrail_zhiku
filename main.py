"""AstrBot entry point for the 星穹智库 public-page lookup plugin."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from astrbot.api import AstrBotConfig, star
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.util import get_astrbot_plugin_data_path

from .services.client import SiteClient
from .services.knowledge import KnowledgeCatalog
from .services.models import ClientConfig
from .services.service import LookupService


def _bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on", "是"}
    return bool(value)


class Main(star.Star):
    """Plugin facade. All website access is delegated to ``LookupService``."""

    def __init__(self, context: star.Context, config: AstrBotConfig) -> None:
        super().__init__(context)
        self.config = self._load_config(config)
        self.client = SiteClient(self.config)
        self.service = LookupService(self.client)
        self.knowledge = KnowledgeCatalog()

    @staticmethod
    def _load_config(raw: AstrBotConfig) -> ClientConfig:
        return ClientConfig(
            site_base_url="https://sr.appfeng.com/",
            api_base_url="https://sr.appfeng.com/json/",
            api_enabled=True,
            request_timeout=15,
            cache_ttl=3600,
            news_cache_ttl=300,
            max_concurrency=3,
            user_agent="astrbot_plugin_starrail_zhiku/0.4.3",
            enable_commands=_bool(raw.get("enable_commands"), True),
            enable_llm_tools=_bool(raw.get("enable_llm_tools"), True),
            enable_basics_knowledge=_bool(raw.get("enable_basics_knowledge"), True),
            cache_dir=Path(get_astrbot_plugin_data_path()) / "astrbot_plugin_starrail_zhiku",
        )

    async def terminate(self) -> None:
        await self.client.close()

    async def _lookup(self, kind: str, query: str) -> dict[str, Any]:
        if not self.config.enable_llm_tools:
            return {"ok": False, "status": "DISABLED", "message": "LLM 工具已在插件配置中关闭"}
        payload = await self.service.lookup(kind, query)
        if self.config.enable_basics_knowledge:
            payload["knowledge_context"] = self.knowledge.context(query)
            payload["knowledge_instruction"] = (
                "涉及战斗机制、速度、伤害、能量、击破、行迹或剧情关系时，"
                "先应用 knowledge_context，再使用站点 JSON 事实。"
            )
        return payload

    @staticmethod
    def _json(payload: dict[str, Any]) -> str:
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    @staticmethod
    def _command_text(payload: dict[str, Any]) -> str:
        if not payload.get("ok"):
            return f"{payload.get('message', '未找到资料')}\n来源：{payload.get('source_url', '')}"
        data = payload.get("data") or {}
        if isinstance(data, dict):
            evidence = data.get("records") or data.get("teams") or data.get("text_excerpt") or ""
        else:
            evidence = data
        evidence_text = str(evidence).replace("\n", " ")[:900]
        return (
            f"{payload.get('source_title', '星穹智库')}\n"
            f"版本：{payload.get('version') or '页面未标注'}\n"
            f"{evidence_text}\n"
            f"来源：{payload.get('source_url', '')}"
        )

    async def _command(self, event: AstrMessageEvent, kind: str, query: str) -> Any:
        if not self.config.enable_commands:
            yield event.plain_result("星穹智库指令已在插件配置中关闭")
            return
        payload = await self.service.lookup(kind, query)
        yield event.plain_result(self._command_text(payload))

    # LLM tools use AstrBot's documented decorator API. The Args block is required
    # because AstrBot builds the tool schema from this docstring.
    @filter.llm_tool(name="sr_character_lookup")
    async def sr_character_lookup(self, event: AstrMessageEvent, query: str):
        """查询星穹智库角色资料。涉及战斗或剧情解释时，先调用 sr_basics_lookup，再调用本工具。

        Args:
            query(string): 角色名。不要凭模型记忆补全未返回的属性。
        """
        return self._json(await self._lookup("character", query))

    @filter.llm_tool(name="sr_lightcone_lookup")
    async def sr_lightcone_lookup(self, event: AstrMessageEvent, query: str):
        """查询星穹智库光锥属性、命途、精炼效果和材料。涉及伤害、能量或机制时先调用 sr_basics_lookup。

        Args:
            query(string): 光锥名称。结果中的 version、site_updated_at、source_url 必须保留。
        """
        return self._json(await self._lookup("lightcone", query))

    @filter.llm_tool(name="sr_relic_lookup")
    async def sr_relic_lookup(self, event: AstrMessageEvent, query: str):
        """查询星穹智库遗器套装、效果和词条。涉及伤害或速度机制时先调用 sr_basics_lookup。

        Args:
            query(string): 遗器套装名称。资料未返回的字段不得自行补全。
        """
        return self._json(await self._lookup("relic", query))

    @filter.llm_tool(name="sr_enemy_lookup")
    async def sr_enemy_lookup(self, event: AstrMessageEvent, query: str):
        """查询星穹智库敌人属性、弱点、掉落和关卡信息。涉及击破或状态时先调用 sr_basics_lookup。

        Args:
            query(string): 敌人名称。工具资料优先于模型记忆。
        """
        return self._json(await self._lookup("enemy", query))

    @filter.llm_tool(name="sr_item_lookup")
    async def sr_item_lookup(self, event: AstrMessageEvent, query: str):
        """查询星穹智库物品详情。 Args: query(string): 物品名称。"""
        return self._json(await self._lookup("item", query))

    @filter.llm_tool(name="sr_ranking_lookup")
    async def sr_ranking_lookup(self, event: AstrMessageEvent, query: str = "当前排行"):
        """查询星穹智库强度排行。 Args: query(string): 模式或筛选关键词。"""
        return self._json(await self._lookup("ranking", query))

    @filter.llm_tool(name="sr_showcase_lookup")
    async def sr_showcase_lookup(self, event: AstrMessageEvent, query: str):
        """通过 UID 查询角色展柜。 Args: query(string): 8 至 11 位游戏 UID。"""
        return self._json(await self._lookup("showcase", query))

    @filter.llm_tool(name="sr_achievement_lookup")
    async def sr_achievement_lookup(self, event: AstrMessageEvent, query: str):
        """查询星穹智库成就名称、分类、条件和星琼奖励。

        Args:
            query(string): 成就名称或条件关键词。若 ok=false 必须告诉用户资料未找到。
        """
        return self._json(await self._lookup("achievement", query))

    @filter.llm_tool(name="sr_team_lookup")
    async def sr_team_lookup(self, event: AstrMessageEvent, query: str):
        """查询星穹智库角色配队、使用率、回合数据和版本信息。涉及速度或回合时先调用 sr_basics_lookup。

        Args:
            query(string): 角色名。请保留返回的版本和来源 URL。
        """
        return self._json(await self._lookup("team", query))

    @filter.llm_tool(name="sr_challenge_lookup")
    async def sr_challenge_lookup(self, event: AstrMessageEvent, query: str):
        """查询星穹智库高难数据。涉及行动值、击破或状态时先调用 sr_basics_lookup。

        Args:
            query(string): 高难模式名或敌人关键词。不要补全页面没有返回的机制。
        """
        return self._json(await self._lookup("challenge", query))

    @filter.llm_tool(name="sr_term_lookup")
    async def sr_term_lookup(self, event: AstrMessageEvent, query: str):
        """查询星穹智库术语词典、战斗机制和状态效果。先调用 sr_basics_lookup 判断术语所属机制。

        Args:
            query(string): 术语或机制关键词。结果中的证据优先于模型记忆。
        """
        return self._json(await self._lookup("term", query))

    @filter.llm_tool(name="sr_basics_lookup")
    async def sr_basics_lookup(
        self,
        event: AstrMessageEvent,
        query: str,
        module: str = "auto",
    ):
        """提供可编辑的崩铁战斗与剧情基础知识，供其他查询工具之前使用。

        Args:
            query(string): 用户问题或需要解释的机制，例如进入战斗后的常态速度。
            module(string): 模块 ID，或 auto 自动选择。可选 combat_speed、combat_action_value、combat_damage、combat_energy、combat_break_status、character_trace、lore_basics。
        """
        if not self.config.enable_basics_knowledge:
            return self._json({"ok": False, "status": "DISABLED", "message": "基础知识模块已关闭"})
        return self._json({"ok": True, **self.knowledge.context(query, module)})

    @filter.llm_tool(name="sr_version_news")
    async def sr_version_news(self, event: AstrMessageEvent, query: str = "当前版本"):
        """查询星穹智库当前版本、活动、角色、光锥和官方资讯。

        Args:
            query(string): 可填写版本或资讯关键词，留空查询当前版本。
        """
        return self._json(await self._lookup("news", query))

    @filter.command("sr角色")
    async def cmd_character(self, event: AstrMessageEvent, query: str = ""):
        """/sr角色 <角色名>"""
        async for result in self._command(event, "character", query):
            yield result

    @filter.command("sr光锥")
    async def cmd_lightcone(self, event: AstrMessageEvent, query: str = ""):
        """/sr光锥 <光锥名>"""
        async for result in self._command(event, "lightcone", query):
            yield result

    @filter.command("sr遗器")
    async def cmd_relic(self, event: AstrMessageEvent, query: str = ""):
        """/sr遗器 <遗器名>"""
        async for result in self._command(event, "relic", query):
            yield result

    @filter.command("sr敌人")
    async def cmd_enemy(self, event: AstrMessageEvent, query: str = ""):
        """/sr敌人 <敌人名>"""
        async for result in self._command(event, "enemy", query):
            yield result

    @filter.command("sr成就")
    async def cmd_achievement(self, event: AstrMessageEvent, query: str = ""):
        """/sr成就 <关键词>"""
        async for result in self._command(event, "achievement", query):
            yield result

    @filter.command("sr配队")
    async def cmd_team(self, event: AstrMessageEvent, query: str = ""):
        """/sr配队 <角色名>"""
        async for result in self._command(event, "team", query):
            yield result

    @filter.command("sr高难")
    async def cmd_challenge(self, event: AstrMessageEvent, query: str = ""):
        """/sr高难 <模式名>"""
        async for result in self._command(event, "challenge", query):
            yield result

    @filter.command("sr术语")
    async def cmd_term(self, event: AstrMessageEvent, query: str = ""):
        """/sr术语 <关键词>"""
        async for result in self._command(event, "term", query):
            yield result

    @filter.command("sr基础知识")
    async def cmd_basics(self, event: AstrMessageEvent, query: str = ""):
        """管理可编辑的崩铁基础知识。

        用法：/sr基础知识 列表、/sr基础知识 查看 <模块ID>、/sr基础知识 修改 <模块ID> <内容>
        """
        if not self.config.enable_commands:
            yield event.plain_result("星穹智库指令已在插件配置中关闭")
            return
        parts = query.strip().split(maxsplit=2)
        if not parts or parts[0] == "列表":
            items = "\n".join(f"{module_id}  {title}" for module_id, title in self.knowledge.list_items())
            yield event.plain_result(
                "可编辑模块：\n"
                f"{items}\n\n"
                "查看：/sr基础知识 查看 <模块ID>\n"
                "修改：/sr基础知识 修改 <模块ID> <新的 Markdown 内容>"
            )
            return
        if parts[0] in {"查看", "读", "show"} and len(parts) >= 2:
            module = self.knowledge.get(parts[1])
            if module is None:
                yield event.plain_result(f"未知基础知识模块：{parts[1]}")
            else:
                yield event.plain_result(f"{module.title}\n\n{module.content}")
            return
        if parts[0] in {"修改", "更新", "set"} and len(parts) == 3:
            try:
                module = self.knowledge.update(parts[1], parts[2])
            except KeyError:
                yield event.plain_result(f"未知基础知识模块：{parts[1]}")
            except ValueError as exc:
                yield event.plain_result(str(exc))
            else:
                yield event.plain_result(f"已更新基础知识模块：{module.module_id}")
            return
        yield event.plain_result(
            "用法：/sr基础知识 列表、/sr基础知识 查看 <模块ID>、"
            "/sr基础知识 修改 <模块ID> <内容>"
        )

    @filter.command("sr版本")
    async def cmd_news(self, event: AstrMessageEvent, query: str = "当前版本"):
        """/sr版本"""
        async for result in self._command(event, "news", query):
            yield result
