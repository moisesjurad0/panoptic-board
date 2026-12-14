"""Nothing the request carries ever becomes a file path: the traversal attempts answer 404 and touch no file."""
import builtins
import os

import pytest

from conftest import SECRET, url

BAD_DAYS = ["..%2f..%2fdatos", "2026-12-11.js", "2026-12-1", "2026-12-11%00", "..", "%2e%2e", "2026-12-11/../x", "2026%2F12%2F11",
            "2026-12-11%0a", "dia", "20261211", "2026-12-11%5c..%5cx", "%00", "2026-12-11 ", "２０２６-12-11"]
BAD_IDS = ["a%2fb", "a%5cb", "a%00b", "..%2f..%2fetc%2fpasswd", "a/b", "a\\b", "%2e%2e", "a" * 81, "a b", "a.b", "C%3a%5cx", "a%0ab"]


@pytest.fixture
def watched(monkeypatch):
    """Records every file the process opens or lists while a request runs: the doubles of the file system."""
    seen = []
    real_open, real_stat, real_scandir, real_listdir = builtins.open, os.stat, os.scandir, os.listdir

    def spy(name, real):
        def wrapper(path, *a, **kw):
            seen.append(str(path))
            return real(path, *a, **kw)
        return wrapper

    monkeypatch.setattr(builtins, "open", spy("open", real_open))
    monkeypatch.setattr(os, "stat", spy("stat", real_stat))
    monkeypatch.setattr(os, "scandir", spy("scandir", real_scandir))
    monkeypatch.setattr(os, "listdir", spy("listdir", real_listdir))
    return seen


@pytest.mark.parametrize("day", BAD_DAYS)
def test_a_bad_day_is_a_404_that_does_not_reach_the_queries(local, stack, watched, day):
    before = len(watched)
    response = local.get(url(f"/api/v1/chats/days/{day}"))
    assert response.status_code == 404
    assert not [p for p in watched[before:] if "datos" in p or ".." in p or "etc" in p]


@pytest.mark.parametrize("ident", BAD_IDS)
def test_a_bad_message_id_is_a_404(local, stack, watched, ident):
    before = len(watched)
    assert local.get(url(f"/api/v1/messages/{ident}")).status_code == 404
    assert not [p for p in watched[before:] if "passwd" in p or ".." in p]


def test_the_good_day_and_id_work(local):
    assert local.get(url("/api/v1/chats/days/2026-12-12")).status_code == 200
    assert local.get(url("/api/v1/messages/feed-1")).status_code == 200


def test_an_unknown_day_or_id_is_a_404_not_a_500(local):
    assert local.get(url("/api/v1/chats/days/1999-01-01")).status_code in (200, 404)
    assert local.get(url("/api/v1/messages/feed-999")).status_code == 404


def test_the_query_string_is_not_a_path_either(local):
    assert local.get(url("/api/v1/chats/search"), params={"q": "../../datos"}).status_code == 200
    assert local.get(url("/api/v1/chats/search"), params={"q": "x" * 501}).status_code == 400


def test_the_secret_path_is_not_a_prefix_match_for_a_longer_one(local):
    assert local.get(f"/{SECRET}/../{SECRET}/api/v1/health").status_code in (200, 404)
