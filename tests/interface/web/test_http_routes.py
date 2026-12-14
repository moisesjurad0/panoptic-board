"""The /api/v1 contract: the board with its ETag and cache, the chats from SQLite, the health that the same listener answers."""
import threading

from conftest import SECRET, make_client, url


# ---------------------------------------------------------------- board
def test_the_board_comes_in_the_contract_envelope(stack, local):
    response = local.get(url("/api/v1/board"))
    body = response.json()
    assert response.status_code == 200 and response.headers["content-type"].startswith("application/json")
    assert body["schema"] == "board/1" and body["version"] == "fp-1" and body["stale"] is False
    assert body["data"] == {"conteo": {"decisiones": 2}, "cards": [], "now": "2026-12-14 10:00"}
    assert response.headers["etag"] == '"fp-1"'


def test_the_second_request_with_the_etag_is_a_304_and_computes_nothing(stack, local):
    first = local.get(url("/api/v1/board"))
    again = local.get(url("/api/v1/board"), headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304 and again.content == b"" and again.headers["etag"] == first.headers["etag"]
    assert stack["board"].computed == 1


def test_a_list_of_etags_and_a_weak_one_also_match(local):
    etag = local.get(url("/api/v1/board")).headers["etag"]
    assert local.get(url("/api/v1/board"), headers={"If-None-Match": f'"zzz", W/{etag}'}).status_code == 304
    assert local.get(url("/api/v1/board"), headers={"If-None-Match": '"zzz"'}).status_code == 200


def test_a_change_in_the_data_changes_the_etag(stack, local):
    first = local.get(url("/api/v1/board"))
    stack["board"].fingerprint_value = "fp-2"
    stack["board"].data = {"conteo": {"decisiones": 3}, "cards": []}
    second = local.get(url("/api/v1/board"), headers={"If-None-Match": first.headers["etag"]})
    assert second.status_code == 200 and second.headers["etag"] == '"fp-2"' and stack["board"].computed == 2


def test_a_new_fingerprint_over_the_same_content_is_still_a_304(stack, local):
    first = local.get(url("/api/v1/board"))
    stack["board"].fingerprint_value = "fp-2"                       # the minute moved, nothing else did
    second = local.get(url("/api/v1/board"), headers={"If-None-Match": first.headers["etag"]})
    assert second.status_code == 304 and stack["board"].computed == 2


def test_the_board_is_gzipped_when_the_client_accepts_it(local):
    response = local.get(url("/api/v1/board"), headers={"Accept-Encoding": "gzip"})
    assert response.headers.get("content-encoding") == "gzip" and response.json()["schema"] == "board/1"
    plain = local.get(url("/api/v1/board"), headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.json() == response.json()


def test_a_failing_build_serves_the_last_good_marked_stale(stack, local):
    good = local.get(url("/api/v1/board")).json()
    stack["board"].fingerprint_value, stack["board"].fail = "fp-2", True
    response = local.get(url("/api/v1/board"))
    body = response.json()
    assert response.status_code == 200 and body["stale"] is True and body["version"] == "fp-1" and body["data"] == good["data"]
    assert response.headers["etag"] != '"fp-1"'


def test_with_no_good_board_to_serve_it_is_a_503_that_says_nothing_of_the_cause(stack, local):
    stack["board"].fail = True
    response = local.get(url("/api/v1/board"))
    assert response.status_code == 503 and "blew up" not in response.text and SECRET not in response.text


def test_ten_simultaneous_cold_requests_compute_once(stack):
    clients = [make_client(stack) for _ in range(10)]
    stack["board"].compute_gate = None
    results = []
    threads = [threading.Thread(target=lambda c=c: results.append(c.get(url("/api/v1/board")).status_code)) for c in clients]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert results == [200] * 10 and stack["board"].computed == 1


def test_head_on_the_board_is_allowed_and_has_no_body(local):
    response = local.head(url("/api/v1/board"))
    assert response.status_code == 200 and response.content == b""


# ---------------------------------------------------------------- chats
def test_the_chat_index_has_the_shape_of_the_page_today(local):
    body = local.get(url("/api/v1/chats/index")).json()
    assert set(body) == {"generado", "total", "dias", "sesiones"} and body["total"] == 3
    assert body["dias"][0]["dia"] == "2026-12-12"


def test_a_day_has_the_shape_of_hist_dia(local):
    body = local.get(url("/api/v1/chats/days/2026-12-12")).json()
    assert body["dia"] == "2026-12-12" and len(body["mensajes"]) == 3
    assert {"id", "t", "who", "text", "sesion"} <= set(body["mensajes"][0]) and body["truncated"] is False


def test_a_day_pages_with_limit_and_before(local):
    first = local.get(url("/api/v1/chats/days/2026-12-12"), params={"limit": 2}).json()
    assert len(first["mensajes"]) == 2 and first["next"] is not None
    rest = local.get(url("/api/v1/chats/days/2026-12-12"), params={"limit": 2, "before": first["next"]}).json()
    assert len(rest["mensajes"]) == 1 and rest["next"] is None


def test_the_search_finds_words_and_pages(local):
    body = local.get(url("/api/v1/chats/search"), params={"q": "tailscale"}).json()
    assert [h["id"] for h in body["hits"]] == ["feed-3", "feed-1"] and body["next"] is None
    assert {"id", "ts", "author", "day", "snippet"} <= set(body["hits"][0])
    one = local.get(url("/api/v1/chats/search"), params={"q": "tailscale", "limit": 1}).json()
    assert len(one["hits"]) == 1 and one["next"] is not None


def test_the_search_limit_is_capped_and_a_bad_one_is_a_400(local):
    assert local.get(url("/api/v1/chats/search"), params={"q": "tailscale", "limit": 5000}).status_code == 200
    assert local.get(url("/api/v1/chats/search"), params={"q": "tailscale", "limit": "many"}).status_code == 400
    assert local.get(url("/api/v1/chats/search")).status_code == 400


def test_a_message_comes_with_its_meta_and_body(local):
    body = local.get(url("/api/v1/messages/feed-1")).json()
    assert body["id"] == "feed-1" and "tailscale" in body["body"] and body["truncated"] is False


def test_the_chats_are_read_only_routes(local):
    for path in ("/api/v1/chats/index", "/api/v1/chats/days/2026-12-12", "/api/v1/chats/search", "/api/v1/messages/feed-1"):
        assert local.post(url(path), content=b"{}", headers={"Content-Type": "application/json"}).status_code in (404, 405)


# ---------------------------------------------------------------- health
def test_health_answers_from_the_same_listener_and_reflects_the_real_watermark(stack, local):
    body = local.get(url("/api/v1/health")).json()
    assert body["listening"] is True
    assert body["watermarks"]["messages"] == 3 == stack["queries"].status()["watermark"]
    assert set(body) >= {"listening", "version", "ingest_lag_s", "watermarks", "last_ms", "cache_hit_ratio", "cpu_s_last_min", "rss_mb"}


def test_health_reports_the_cache_hit_ratio_and_the_board_version(stack, local):
    assert local.get(url("/api/v1/health")).json()["version"] is None
    local.get(url("/api/v1/board"))
    local.get(url("/api/v1/board"))
    body = local.get(url("/api/v1/health")).json()
    assert body["version"] == "fp-1" and body["cache_hit_ratio"] == 0.5


def test_health_does_not_leak_paths_or_the_secret(local):
    text = local.get(url("/api/v1/health")).text
    assert SECRET not in text and ":\\" not in text and "/tmp" not in text


def test_health_follows_the_watermark_after_a_new_message(stack, local):
    from panoptic_board import composition, profiles
    from feedkit import feed_text
    feeds = stack["tmp"] / "feeds"
    (feeds / "feed-4.md").write_text(feed_text(4, body="cuarto"), encoding="utf-8")
    profile = profiles.load("generic", feeds=feeds, db=stack["tmp"] / "x.sqlite")
    composition.build_indexer(profile).run()
    assert local.get(url("/api/v1/health")).json()["watermarks"]["messages"] == 4
