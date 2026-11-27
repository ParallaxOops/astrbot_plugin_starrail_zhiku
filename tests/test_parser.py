from pathlib import Path

from services.parser import SiteParser

FIXTURES = Path(__file__).parent / "fixtures"


def parse(name: str, kind: str, query: str = ""):
    html = (FIXTURES / name).read_text(encoding="utf-8")
    return SiteParser().parse(kind, f"https://sr.appfeng.com/{kind}", html, query)


def test_character_page_extracts_version_sections_and_fields():
    page = parse("character.html", "character", "阿哈")
    assert page.version == "4.7"
    assert page.site_updated_at == "2026-11-15"
    assert "技能" in page.data["sections"]
    assert "属性" in " ".join(page.data["fields"].values())


def test_lightcone_and_relic_pages_keep_evidence():
    lightcone = parse("lightcone.html", "lightcone", "阿哈")
    relic = parse("relic.html", "relic", "欢愉")
    assert "精炼效果" in lightcone.data["sections"]
    assert "突破材料" in lightcone.data["sections"]
    assert "2 件套" in relic.data["sections"]


def test_achievement_team_and_challenge_pages_extract_matches():
    achievement = parse("achievement.html", "achievement", "欢乐的阿哈")
    team = parse("team.html", "team", "流萤")
    challenge = parse("challenge.html", "challenge", "混沌回忆")
    assert achievement.data["records"]
    assert team.data["teams"]
    assert challenge.data["challenge_links"]


def test_unknown_query_is_explicitly_warned():
    page = parse("character.html", "character", "不存在的人物")
    assert page.warnings
