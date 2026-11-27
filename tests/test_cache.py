from services.cache import JsonCache


def test_cache_hit_and_clear(tmp_path):
    cache = JsonCache(tmp_path)
    cache.set("https://example.test", {"text": "evidence", "status_code": 200}, ttl=60, now=100)
    assert cache.get("https://example.test", now=101)["text"] == "evidence"
    assert cache.get("https://example.test", now=161) is None
    cache.set("https://example.test", {"text": "new"}, ttl=60, now=100)
    assert cache.clear() == 1
    assert list(tmp_path.glob("*.json")) == []
