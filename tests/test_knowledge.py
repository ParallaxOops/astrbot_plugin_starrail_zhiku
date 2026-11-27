from pathlib import Path

from services.knowledge import KnowledgeCatalog


def test_speed_question_selects_speed_and_action_modules():
    catalog = KnowledgeCatalog(Path(__file__).parents[1] / "knowledge")
    context = catalog.context("阿格莱雅进入战斗后的常态速度是多少？")
    selected = {item["id"] for item in context["selected_modules"]}
    assert "combat_speed" in selected
    assert "combat_action_value" in selected
    assert "先应用这些基础知识" in context["instruction"]


def test_build_and_skill_level_rules_are_selected_for_state_calculation():
    catalog = KnowledgeCatalog(Path(__file__).parents[1] / "knowledge")
    context = catalog.context("阿格莱雅大招满层时，带遗器的常态速度是多少？")
    selected = {item["id"] for item in context["selected_modules"]}
    assert "combat_build_state" in selected
    assert "character_trace" in selected


def test_explicit_module_is_editable_and_scoped():
    catalog = KnowledgeCatalog(Path(__file__).parents[1] / "knowledge")
    context = catalog.context("速度", "combat_speed")
    assert [item["id"] for item in context["selected_modules"]] == ["combat_speed"]
    assert "常态速度" in context["selected_modules"][0]["content"]


def test_module_update_persists_editable_markdown(tmp_path):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    (knowledge_dir / "index.json").write_text(
        '{"modules":[{"id":"demo","title":"演示","file":"demo.md","keywords":[]}]}'
    )
    (knowledge_dir / "demo.md").write_text("旧内容")
    catalog = KnowledgeCatalog(knowledge_dir)

    module = catalog.update("demo", "新内容\n\n- 规则")

    assert module.content == "新内容\n\n- 规则"
    assert (knowledge_dir / "demo.md").read_text() == "新内容\n\n- 规则\n"
