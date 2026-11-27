import json

import httpx
import pytest

from services.client import SiteClient
from services.errors import SiteUnavailableError
from services.models import ClientConfig
from services.service import LookupService


def make_client(tmp_path, handler):
    config = ClientConfig(site_base_url="https://sr.appfeng.com/", cache_dir=tmp_path)
    client = SiteClient(config)
    client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return client


@pytest.mark.asyncio
async def test_lookup_returns_legal_json_and_source(tmp_path):
    index = '<html><title>角色图鉴 - 星穹智库</title><p>版本 4.7 数据更新 2026-11-15</p><a href="/character/1511">星神★阿哈</a></html>'
    detail = '<html><title>星神★阿哈 - 星穹智库</title><h1>星神★阿哈</h1><p>属性 量子 命途 欢愉</p></html>'

    async def handler(request):
        return httpx.Response(200, text=detail if request.url.path.endswith("/1511") else index, request=request)

    client = make_client(tmp_path, handler)
    result = await LookupService(client).lookup("character", "阿哈")
    json.dumps(result, ensure_ascii=False)
    assert result["ok"] is True
    assert result["source_url"].endswith("/character/1511")
    assert result["version"] == "4.7"
    await client.close()


@pytest.mark.asyncio
async def test_character_json_exposes_trace_eidolon_material_links(tmp_path):
    index = '<html><title>角色图鉴 - 星穹智库</title><a href="/character/1402">阿格莱雅</a></html>'
    avatar = {
        "i": {"n": "阿格莱雅", "c": "雷", "p": "记忆", "d": "介绍"},
        "s": {
            "main": [{"s": [{"n": "刺纹之蜜", "d": "造成 #1[i]% 伤害", "pl": [[1.4]]}]}],
            "branch": [{"i": 1402101, "n": "短视之惩", "d": "攻击力提高", "children": []}],
        },
        "e": [{"n": "飘曳金星的行列", "d": "星魂效果", "i": 140201}],
        "l": {"i": [[{"n": "信用点", "nu": 100, "s": 3, "ic": "2"}]]},
    }

    async def handler(request):
        path = request.url.path
        if path == "/character":
            return httpx.Response(200, text=index, request=request)
        if path == "/":
            return httpx.Response(200, text="<html><p>版本 4.7 数据更新 2026-11-15</p></html>", request=request)
        if path.endswith("/version.json"):
            raise AssertionError("JSON lookup should not request version.json")
        if path.endswith("/avatar/1402.json"):
            return httpx.Response(200, json=avatar, request=request)
        if path.endswith("/build/1402.json"):
            return httpx.Response(200, json={}, request=request)
        return httpx.Response(404, request=request)

    config = ClientConfig(cache_dir=tmp_path, api_enabled=True, api_base_url="https://sr.appfeng.com/json/")
    client = SiteClient(config)
    client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await LookupService(client).lookup("character", "阿格莱雅")
    assert result["ok"] is True
    assert result["data"]["trace_nodes"][0]["name"] == "短视之惩"
    assert result["data"]["eidolons"][0]["description"] == "星魂效果"
    assert result["data"]["materials"][0]["name"] == "信用点"
    await client.close()


@pytest.mark.asyncio
async def test_unknown_query_returns_no_evidence(tmp_path):
    async def handler(request):
        return httpx.Response(200, text="<html><title>角色图鉴 - 星穹智库</title><p>版本 4.7</p></html>", request=request)

    client = make_client(tmp_path, handler)
    result = await LookupService(client).lookup("character", "不存在")
    assert result["ok"] is False
    assert result["status"] == "NO_EVIDENCE"
    await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [403, 429, 500])
async def test_http_error_is_degraded(status, tmp_path):
    async def handler(request):
        return httpx.Response(status, request=request)

    client = make_client(tmp_path, handler)
    with pytest.raises(SiteUnavailableError):
        await client.fetch("https://sr.appfeng.com/character")
    await client.close()


@pytest.mark.asyncio
async def test_timeout_is_retried_and_degraded(tmp_path):
    async def handler(request):
        raise httpx.ReadTimeout("timeout", request=request)

    client = make_client(tmp_path, handler)
    with pytest.raises(SiteUnavailableError):
        await client.fetch("https://sr.appfeng.com/character")
    await client.close()
