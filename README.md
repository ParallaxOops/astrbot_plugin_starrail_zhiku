# 星穹智库 AstrBot 插件

面向 AstrBot LLM 的《崩坏：星穹铁道》资料查询插件。插件访问星穹智库公开 SSR 页面和 JSON 接口，将带来源、版本、更新时间和证据的结构化结果交给 LLM 组织回答。

## LLM 工具

`sr_character_lookup` 角色详情、技能、行迹、星魂、材料和关联链接。`sr_lightcone_lookup` 光锥详情。`sr_relic_lookup` 遗器套装。`sr_enemy_lookup` 敌对单位。`sr_item_lookup` 物品。`sr_achievement_lookup` 任意成就。`sr_team_lookup` 配队和二级队伍详情。`sr_ranking_lookup` 强度排行。`sr_challenge_lookup` 四种高难模式。`sr_showcase_lookup` UID 展柜。`sr_version_news` 版本资讯。`sr_term_lookup` 术语。`sr_basics_lookup` 本地基础知识。

查询结果包含 `ok`、`version`、`site_updated_at`、`source_url`、`data` 和 `warnings`，由 LLM 负责组织最终回答。涉及速度、伤害、能量、击破、行动值、状态或剧情关系时，应先调用 `sr_basics_lookup`。

支持 `/sr角色`、`/sr光锥`、`/sr遗器`、`/sr敌人`、`/sr物品`、`/sr成就`、`/sr配队`、`/sr排行`、`/sr展柜`、`/sr高难`、`/sr术语`、`/sr版本` 和 `/sr基础知识`。

首页检索、跃迁记录、小游戏、模拟宇宙和自定义排行不注册为插件功能。术语词典保留现状。

## 数据策略

角色、光锥、遗器、敌对和物品先读索引再读详情。角色详情优先读 `/json/avatar/{id}.json` 和 `/json/build/{id}.json`，提取技能等级、行迹树、节点说明、星魂、材料和真实链接。成就优先读 `/json/achievement.json`。配队读索引和 `/team/{角色ID}`。排行读 `/tierList`。高难读 `/challenge/moc`、`pure`、`apo`、`arb`。展柜调用 `/api/show?uid={uid}`。

JSON 请求不读取 `version.json`，也不附加资源版本参数。插件使用异步 `httpx`、磁盘缓存、并发限制和重试。游戏数据只新增，不进行旧版本删除检查。

## 安装和配置

将目录复制到 AstrBot 的 `data/plugins/astrbot_plugin_starrail_zhiku/`，或在 WebUI 上传压缩包，安装依赖后重载插件。当前版本为 `0.4.3`，兼容 `>=4.30.0b1,<5`。配置界面只保留 LLM 工具、用户指令和基础知识开关。站点地址、公开 JSON、超时、缓存和并发参数按当前默认值固定在代码中。

## 开发测试

```powershell
python -m pip install -e .
python -m pip install pytest pytest-asyncio ruff
python -m pytest -q
ruff check .
```

`tests/fixtures/` 提供离线回归数据。运行缓存位于 AstrBot 插件数据目录，不提交缓存、令牌或 AstrBot 私密配置。

## Git 提交

插件目录本身是独立 Git 仓库。提交前运行 `git status`、`python -m pytest -q` 和 `ruff check .`，然后执行 `git add .` 与 `git commit -m "feat: update Star Rail knowledge lookup"`。

## 目录

`main.py` 是 AstrBot 入口，`services/client.py` 负责请求和缓存，`services/parser.py` 负责页面解析，`services/service.py` 负责查询编排，`knowledge/` 保存可编辑基础知识，`tests/` 保存离线测试。

