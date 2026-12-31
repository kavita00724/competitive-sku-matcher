"""Regression tests for matching, pricing, live extraction, and the sample flow."""

import csv
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from sku_matcher.demo import example_attributes
from sku_matcher.extraction import ExtractionError, Usage, extract
from sku_matcher.matcher import CatalogError, Product, analyze, export_csv, read_catalog
from sku_matcher.retail_demo import (
    AMAZON_CATALOG,
    OWN_SAMPLE,
    RIVAL_SAMPLE,
    ZALANDO_CATALOG,
    retail_attributes,
    retail_records,
)

ROOT = Path(__file__).resolve().parents[1]


def test_sample_prices_and_match_outcomes():
    own = read_catalog(OWN_SAMPLE.read_bytes(), own=True)
    rivals = read_catalog(RIVAL_SAMPLE.read_bytes(), own=False)
    rows = {
        row["Own SKU"]: row
        for row in analyze(own, rivals, example_attributes(), Decimal(25))
    }
    dove = rows["SKU-101"]
    assert dove["Status"] == "Comparable pack"
    assert dove["Own per basis"] == Decimal("1.00")
    assert dove["Competitor per basis"] == Decimal("0.80")
    assert dove["Competitor gap %"] == Decimal(-20)
    assert dove["Margin at parity %"] == Decimal("19.23")
    assert dove["Margin risk"] == "Below target"
    assert rows["SKU-102"]["Status"] == "Exact match"
    assert rows["SKU-103"]["Status"] == "Manual review"
    assert "Competitor gap %" not in rows["SKU-103"]
    assert rows["SKU-104"]["Margin risk"] == "Cost missing"
    assert rows["SKU-105"]["Status"] == "No match"


@pytest.mark.parametrize("bad_price", ["0", "-2", "NaN", "Infinity", "7e6"])
def test_rejects_invalid_prices(bad_price):
    with pytest.raises(CatalogError, match="Line 2"):
        read_catalog(
            f"sku,title,price,currency\nA,Tea,{bad_price},EUR".encode(), own=True
        )


def test_rejects_duplicate_skus():
    with pytest.raises(CatalogError, match="Duplicate SKU"):
        read_catalog(b"sku,title,price,currency\nA,Tea,3,EUR\nA,Coffee,4,EUR", own=True)


def test_rejects_currency_mismatch():
    own = read_catalog(b"sku,title,price,currency\nA,Tea,3,EUR", own=True)
    rival = read_catalog(b"sku,title,price,currency\nB,Tea,4,USD", own=False)
    with pytest.raises(CatalogError, match="shared currency"):
        analyze(own, rival, {}, Decimal(25))


def test_export_keeps_decimals_and_escapes_spreadsheet_formulas():
    result = export_csv([{"SKU": "=1+1", "Gap": Decimal("-20.00")}])
    assert list(csv.DictReader(result.splitlines())) == [
        {"SKU": "'=1+1", "Gap": "-20.00"}
    ]


def fake_response(output_text, status="completed"):
    return SimpleNamespace(
        status=status,
        output_text=output_text,
        usage=SimpleNamespace(
            input_tokens=100,
            output_tokens=50,
            input_tokens_details=SimpleNamespace(cached_tokens=10),
        ),
    )


def test_extraction_deduplicates_titles_and_tracks_cost():
    client = Mock()
    client.responses.create.return_value = fake_response(
        '{"items":[{"id":0,"product":{"brand":"Acme","family":"Tea","variant":null,'
        '"pack_count":1,"size_per_pack":50,"unit":"g","waist_inches":null,"inseam_inches":null}}]}',
    )
    results, usage = extract(client, "gpt-6-luna", ["Acme Tea 50 g", "Acme Tea 50 g"])
    assert results["Acme Tea 50 g"].variant is None
    assert usage == Usage(input=100, cached=10, output=50)
    assert usage.estimate("gpt-6-luna") == Decimal("0.0000341")
    client.responses.create.assert_called_once()
    assert client.responses.create.call_args.kwargs["store"] is False


@pytest.mark.parametrize("output", ["", '{"items":[]}', "invalid JSON"])
def test_extraction_reports_unusable_responses_with_usage(output):
    client = Mock()
    client.responses.create.return_value = fake_response(output)
    with pytest.raises(ExtractionError) as error:
        extract(client, "gpt-6-luna", ["Acme Tea 50 g"])
    assert error.value.usage.input == 100


def test_rejects_zero_pack_size():
    with pytest.raises(ValueError, match="Invalid pack size"):
        Product(
            brand="Acme",
            family="Tea",
            variant="Mint",
            pack_count=1,
            size_per_pack=0,
            unit="g",
            waist_inches=None,
            inseam_inches=None,
        )


def test_streamlit_sample_and_margin_controls():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    assert not app.exception
    app.get("button_group")[0].set_value("Margin walkthrough").run()
    assert not app.exception
    assert [metric.value for metric in app.metric] == ["3", "1", "1"]
    assert len(app.dataframe[0].value) == 5
    app.slider[0].set_value(15).run()
    assert app.metric[1].value == "0"
    app.multiselect[0].set_value(["Exact match"]).run()
    assert list(app.dataframe[0].value["Own SKU"]) == ["SKU-102"]


def test_retail_demo_has_100_public_listings_with_priced_jeans_and_perfume():
    labels = retail_attributes(retail_records())
    zalando = read_catalog(ZALANDO_CATALOG.read_bytes(), own=True)
    amazon = read_catalog(AMAZON_CATALOG.read_bytes(), own=False)
    assert len(zalando) == len(amazon) == 50
    for path in (ZALANDO_CATALOG, AMAZON_CATALOG):
        with path.open(encoding="utf-8", newline="") as data:
            rows = list(csv.DictReader(data))
        assert {row["category"] for row in rows} == {"Perfume", "Jeans"}
        assert all(
            row["source_url"].startswith("https://") and row["observed_on"]
            for row in rows
        )
    results = analyze(zalando, amazon, labels, Decimal(25))
    assert len({row["Own SKU"] for row in results}) == 50
    priced = [row for row in results if "Basis" in row]
    assert {row["Basis"] for row in priced} == {"100 ml", "1 pair"}
    assert all(row["Margin risk"] == "Cost missing" for row in priced)
    jeans = [row for row in priced if row["Basis"] == "1 pair"]
    assert len(jeans) == 3
    for row in jeans:
        left, right = labels[row["Own listing"]], labels[row["Competitor listing"]]
        assert left.waist_inches == right.waist_inches
        assert left.inseam_inches == right.inseam_inches
        assert row["Status"] == "Exact match"


def test_streamlit_public_demo_runs_without_key():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    assert app.get("button_group")[0].value == "Market overview"
    assert not app.exception
    assert [metric.value for metric in app.metric] == [
        "100",
        "14%",
        "19",
        "Unavailable",
        "€98.95",
        "€59.99",
    ]
    assert not app.slider
    assert "39.37%" in app.info[0].value
    assert any('href="#contact"' in item.proto.body for item in app.get("html"))
    assert app.subheader[-1].value == "Contact"
    assert "mailto:kavita00724@gmail.com" in app.markdown[-1].value
    assert len(app.dataframe[0].value) >= 50
    app.selectbox[0].set_value("Jeans").run()
    app.text_input[0].set_value("deep breath").run()
    assert not app.exception
    assert app.dataframe[0].value["Own listing"].str.contains("Deep Breath").all()
    app.get("button_group")[0].set_value("Upload catalogs").run()
    assert not app.exception
    assert len(app.get("file_uploader")) == 2


def test_help_link_opens_a_shareable_guide_and_routes_back():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    assert any('href="?page=help"' in item.proto.body for item in app.get("html"))

    app.query_params["page"] = "help"
    app.run()
    assert not app.exception
    assert app.subheader[0].value == "About & how to use"
    assert "What this tool does" in app.markdown[0].value
    assert "### Inputs" in app.markdown[0].value
    assert "### Outputs" in app.markdown[0].value
    assert "How to use it" in app.markdown[0].value
    assert any('href="?page=overview"' in item.proto.body for item in app.get("html"))
    assert not app.dataframe

    app.query_params["page"] = "overview"
    app.run()
    assert not app.exception
    assert app.get("button_group")[0].value == "Market overview"
