"""API sin base de datos: validación de parámetros, patrón de q, OpenAPI y guardia (D7b, D9, D15, D16)."""
import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_session
from app.api.main import app
from app.api.queries import like_pattern
from tests.integration.conftest import is_read_only


@pytest.fixture
def client():
    app.dependency_overrides[get_session] = lambda: None
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.mark.parametrize("url", [
    "/products?limit=0", "/products?limit=101", "/products?offset=-1",
    "/products?offset=10001", "/products?sort=bad", "/products?sort=id; DROP TABLE x",
    "/offers?sort=price desc", "/products?min_price=-1", "/products?min_price=1.234",
    "/products?in_stock=maybe", "/offers?product_id=abc", "/products/abc",
    "/products?q=" + "x" * 101, "/products?min_offers=0", "/products/abc/comparison",
])
def test_invalid_params_give_422(client, url):
    assert client.get(url).status_code == 422


@pytest.mark.parametrize("url", ["/products", "/offers"])
def test_max_price_below_min_price_is_422(client, url):
    assert client.get(f"{url}?min_price=10&max_price=5").status_code == 422


@pytest.mark.parametrize("raw,expected", [
    ("abc", "%abc%"), ("100%", "%100\\%%"), ("a_b", "%a\\_b%"),
    ("a\\b", "%a\\\\b%"), ("\\%", "%\\\\\\%%"), ("o'brien", "%o'brien%"),
])
def test_like_pattern_escapes_wildcards(raw, expected):
    assert like_pattern(raw) == expected


@pytest.mark.parametrize("sql", ["SELECT 1", " select * from offers", "SHOW statement_timeout",
                                 "SET statement_timeout = 5000"])
def test_guard_allows_reads(sql):
    assert is_read_only(sql)


@pytest.mark.parametrize("sql", [
    "INSERT INTO stores VALUES (1)", "UPDATE offers SET in_stock = false",
    "DELETE FROM offers", "TRUNCATE offers", "COPY offers TO STDOUT",
    "DROP TABLE offers", "CREATE TABLE x (a int)", "ALTER TABLE offers ADD c int",
    "SET search_path = x", "WITH x AS (DELETE FROM offers RETURNING *) SELECT * FROM x",
])
def test_guard_rejects_writes(sql):
    assert not is_read_only(sql)


def test_openapi_documents_the_contract():
    spec = app.openapi()
    paths = spec["paths"]
    assert set(paths) == {
        "/health", "/health/ready", "/stores", "/products", "/products/{product_id}",
        "/products/{product_id}/offers", "/products/{product_id}/comparison", "/offers",
        "/offers/{offer_id}/history", "/products/{product_id}/price-stats", "/price-changes",
        "/facets", "/deals", "/products/{product_id}/history",
        "/auth/register", "/auth/login", "/auth/logout", "/me", "/me/watches",
        "/me/watches/{product_id}", "/auth/verify", "/auth/verify/resend",
    }
    account = {"/auth/register", "/auth/login", "/auth/logout", "/me", "/me/watches",
               "/me/watches/{product_id}", "/auth/verify", "/auth/verify/resend"}
    assert all(list(item) == ["get"] for path, item in paths.items() if path not in account)

    params = {p["name"]: p["schema"] for p in paths["/products"]["get"]["parameters"]}
    assert set(params) == {"q", "store", "category", "min_price", "max_price", "in_stock",
                           "min_offers", "brand", "subcategory", "source_category", "sort", "limit", "offset"}
    limit = params["limit"]
    assert (limit["minimum"], limit["maximum"], limit["default"]) == (1, 100, 20)
    assert params["offset"]["maximum"] == 10_000
    sort_enum = next(x["enum"] for x in params["sort"]["anyOf"] if "enum" in x)
    assert sort_enum == ["price", "-price", "name", "-name", "newest"]

    offer_params = {p["name"] for p in paths["/offers"]["get"]["parameters"]}
    assert "product_id" in offer_params

    assert "404" in paths["/products/{product_id}"]["get"]["responses"]
    assert "404" in paths["/products/{product_id}/offers"]["get"]["responses"]
    assert "404" in paths["/products/{product_id}/comparison"]["get"]["responses"]
    for path, item in paths.items():
        if path not in account and path != "/health":  # v0.9: liveness no toca la base
            assert "503" in item["get"]["responses"]
    assert "422" in paths["/products"]["get"]["responses"]

    schemas = spec["components"]["schemas"]
    assert schemas["OfferOut"]["properties"]["current_price"]["type"] == "string"
    assert schemas["BestOffer"]["properties"]["current_price"]["type"] == "string"
    for name, field in (("HistoryPoint", "price"), ("PriceStats", "min_price"),
                        ("PriceChange", "previous_price")):
        assert schemas[name]["properties"][field]["type"] == "string"
    assert "404" in paths["/offers/{offer_id}/history"]["get"]["responses"]
    assert "404" in paths["/products/{product_id}/price-stats"]["get"]["responses"]
    assert schemas["ComparisonOffer"]["properties"]["current_price"]["type"] == "string"
    assert schemas["ComparisonOffer"]["properties"]["diff_amount"]["type"] == "string"
    assert {"offers_count", "stores_count"} <= set(schemas["ProductOut"]["properties"])
    assert "last_run" in schemas["StoreOut"]["properties"]
