"""Pruebas de fetch_all_pages: recorrido, pausas y comprobaciones de completitud."""

import pytest

import scraper
from fakes import FakeResponse
from scraper import FetchError, IncompleteCatalog, fetch_all_pages

URL = "https://tienda.test/api"


def page(items, total_pages=None, total=None):
    headers = {}
    if total_pages is not None:
        headers["X-WP-TotalPages"] = str(total_pages)
    if total is not None:
        headers["X-WP-Total"] = str(total)
    return FakeResponse(200, items, headers)


def test_three_pages_concatenated(http, sleeps):
    fake = http(page([1, 2], total_pages=3, total=5), page([3, 4]), page([5]))
    params = {"category": 97, "per_page": 2}

    items, expected_total = fetch_all_pages(URL, params)

    assert items == [1, 2, 3, 4, 5]
    assert expected_total == 5
    assert [c["params"] for c in fake.calls] == [
        {"category": 97, "per_page": 2, "page": 1},
        {"category": 97, "per_page": 2, "page": 2},
        {"category": 97, "per_page": 2, "page": 3},
    ]
    assert sleeps == [scraper.PAGE_DELAY_SECONDS] * 2
    assert params == {"category": 97, "per_page": 2}  # no se modificó


def test_valid_header_wins_over_short_first_page(http, sleeps):
    fake = http(page([1], total_pages=2), page([2]))

    items, _ = fetch_all_pages(URL, {"per_page": 10})

    assert items == [1, 2]
    assert len(fake.calls) == 2


def test_missing_header_with_short_first_page_is_one_page(http, sleeps):
    fake = http(page([1, 2]))

    items, expected_total = fetch_all_pages(URL, {"per_page": 10})

    assert items == [1, 2]
    assert expected_total is None
    assert len(fake.calls) == 1
    assert sleeps == []


@pytest.mark.parametrize("bad", ["", "0", "-1", "2.5", "dos"])
def test_invalid_header_with_full_first_page_fails(http, sleeps, bad):
    response = page([1, 2])
    response.headers["X-WP-TotalPages"] = bad
    http(response)

    with pytest.raises(IncompleteCatalog):
        fetch_all_pages(URL, {"per_page": 2})


def test_header_with_spaces_is_accepted(http, sleeps):
    response = page([1])
    response.headers["X-WP-TotalPages"] = " 2 "
    http(response, page([2]))

    items, _ = fetch_all_pages(URL, {"per_page": 1})

    assert items == [1, 2]


def test_too_many_pages_fails(http, sleeps):
    fake = http(page([1], total_pages=scraper.MAX_PAGES + 1))

    with pytest.raises(IncompleteCatalog):
        fetch_all_pages(URL, {"per_page": 1})

    assert len(fake.calls) == 1


def test_empty_page_before_total_fails(http, sleeps):
    http(page([1], total_pages=3), page([]))

    with pytest.raises(IncompleteCatalog):
        fetch_all_pages(URL, {"per_page": 1})


def test_failure_on_page_two(http, sleeps):
    http(page([1], total_pages=2), FakeResponse(404))

    with pytest.raises(FetchError):
        fetch_all_pages(URL, {"per_page": 1})
