"""Competitive SKU Matcher Streamlit entry point."""

from decimal import Decimal
from pathlib import Path

import pandas as pd
import streamlit as st
from openai import OpenAI

from demo import example_attributes
from extraction import RATES, ExtractionError, Usage, extract
from matcher import CatalogError, Status, analyze, export_csv, read_catalog
from retail_demo import AMAZON_CATALOG, ZALANDO_CATALOG, retail_attributes

ROOT = Path(__file__).resolve().parent
OWN_SAMPLE = ROOT / "own_catalog.csv"
RIVAL_SAMPLE = ROOT / "competitor_catalog.csv"
PACK_VERDICTS = {Status.EXACT.value, Status.COMPARABLE.value}


def show_usage(usage: Usage, model: str) -> None:
    cost = usage.estimate(model)
    qualifier = "Reported usage" if usage.unreported else "API usage"
    st.caption(
        f"{qualifier} · {usage.input:,} input tokens ({usage.cached:,} cached) · "
        f"{usage.output:,} output tokens · estimated cost US${cost:.6f}"
    )


def results_view(rows: list[dict]) -> None:
    comparable = [row for row in rows if row["Status"] in PACK_VERDICTS]
    at_risk = [
        row
        for row in comparable
        if row["Margin risk"] in {"Below cost", "Below target"}
    ]
    reviews = [row for row in rows if row["Status"] == Status.REVIEW.value]
    totals = st.columns(3)
    totals[0].metric("Priced comparisons", len(comparable), border=True)
    totals[1].metric("Margin risks", len(at_risk), border=True)
    totals[2].metric("Review candidates", len(reviews), border=True)

    st.subheader("Match results")
    st.caption(
        "A negative price gap means the competitor is cheaper on the same quantity basis."
    )
    choices = [
        status.value
        for status in Status
        if any(row["Status"] == status.value for row in rows)
    ]
    selected = st.multiselect("Match status", choices, default=choices)
    filtered = [row for row in rows if row["Status"] in selected]
    if not filtered:
        st.info("Select a match status to see results.")
        return
    frame = pd.DataFrame(filtered)
    number_columns = [
        "Own price",
        "Competitor price",
        "Own per basis",
        "Competitor per basis",
        "Competitor gap %",
        "Own price at parity",
        "Current margin %",
        "Margin at parity %",
    ]
    for column in number_columns:
        if column in frame:
            frame[column] = pd.to_numeric(frame[column], errors="raise")
    order = [
        "Own SKU",
        "Competitor SKU",
        "Status",
        "Competitor gap %",
        "Margin at parity %",
        "Margin risk",
        "Own price",
        "Competitor price",
        "Currency",
        "Basis",
        "Own per basis",
        "Competitor per basis",
        "Own price at parity",
        "Current margin %",
        "Reason",
        "Own listing",
        "Competitor listing",
    ]
    st.dataframe(
        frame,
        hide_index=True,
        column_order=[column for column in order if column in frame],
        column_config={
            column: st.column_config.NumberColumn(
                column,
                format="%.4f" if "%" not in column else "%.2f",
            )
            for column in number_columns
            if column in frame
        },
        width="stretch",
    )
    st.download_button(
        "Download filtered CSV",
        export_csv(filtered),
        "sku-price-gaps.csv",
        "text/csv",
        on_click="ignore",
    )


def main() -> None:
    st.set_page_config(page_title="Competitive SKU Matcher", layout="wide")
    st.title("Competitive SKU Matcher")
    st.write(
        "Compare pack prices and see what matching a competitor would do to gross margin."
    )

    with st.sidebar:
        mode = st.radio("Data source", ("Sample catalogs", "Upload CSVs"))
        target = Decimal(st.slider("Target gross margin (%)", 0, 100, 25))
        if mode == "Upload CSVs":
            model = st.selectbox("OpenAI model", list(RATES))
            api_key = st.text_input("OpenAI API key", type="password")
            st.caption(
                "Only product titles are sent to OpenAI. Your prices and costs stay in the app."
            )
            st.link_button(
                "OpenAI pricing", "https://developers.openai.com/api/docs/pricing"
            )

    if mode == "Sample catalogs":
        dataset = st.selectbox(
            "Sample dataset", ("Amazon & Zalando · 100 listings", "Margin walkthrough")
        )
        public = dataset.startswith("Amazon")
        if public:
            st.write(
                "Compare 50 Zalando and 50 Amazon Germany listings across women’s perfume and jeans."
            )
            st.caption(
                "Prices observed on 31 December 2026. Costs are unavailable for these public listings."
            )
            with st.expander("Sample CSVs and sources"):
                st.download_button(
                    "Zalando listings",
                    ZALANDO_CATALOG.read_bytes(),
                    ZALANDO_CATALOG.name,
                    "text/csv",
                    on_click="ignore",
                )
                st.download_button(
                    "Amazon listings",
                    AMAZON_CATALOG.read_bytes(),
                    AMAZON_CATALOG.name,
                    "text/csv",
                    on_click="ignore",
                )
        else:
            st.write(
                "Explore five retailer SKUs with synthetic prices and hand-labeled product attributes."
            )
        if st.button("Load sample data", type="primary"):
            st.session_state.sample = dataset
        if st.session_state.get("sample") != dataset:
            return
        own_sample, rival_sample = (
            (ZALANDO_CATALOG, AMAZON_CATALOG) if public else (OWN_SAMPLE, RIVAL_SAMPLE)
        )
        own = read_catalog(own_sample.read_bytes(), own=True)
        rivals = read_catalog(rival_sample.read_bytes(), own=False)
        labels = retail_attributes() if public else example_attributes()
        results_view(analyze(own, rivals, labels, target))
        return

    st.caption(
        "Required columns: sku, title, price, currency. Add cost to your catalog for margin analysis."
    )
    columns = st.columns(2)
    own_file = columns[0].file_uploader("Your catalog", type="csv", max_upload_size=1)
    rival_file = columns[1].file_uploader(
        "Competitor catalog", type="csv", max_upload_size=1
    )
    with st.expander("CSV examples"):
        st.download_button(
            "Retailer CSV", OWN_SAMPLE.read_bytes(), OWN_SAMPLE.name, "text/csv"
        )
        st.download_button(
            "Competitor CSV", RIVAL_SAMPLE.read_bytes(), RIVAL_SAMPLE.name, "text/csv"
        )
    if not own_file or not rival_file:
        return
    try:
        own = read_catalog(own_file.getvalue(), own=True)
        rivals = read_catalog(rival_file.getvalue(), own=False)
        if len({item.currency for item in own + rivals}) != 1:
            raise CatalogError("Use one shared currency across both catalogs.")
    except CatalogError as exc:
        st.error(str(exc))
        return

    run_key = (tuple(own), tuple(rivals), model)
    if st.button(
        "Analyze listings", type="primary", disabled=not bool(api_key.strip())
    ):
        st.session_state.pop("live_run", None)
        try:
            with (
                st.spinner("Extracting attributes from the listing titles…"),
                OpenAI(api_key=api_key.strip(), timeout=45.0, max_retries=0) as client,
            ):
                attributes, usage = extract(
                    client, model, [item.title for item in own + rivals]
                )
            st.session_state.live_run = (run_key, attributes, usage)
        except ExtractionError as exc:
            st.error(str(exc))
            show_usage(exc.usage, model)
            return
    cached_run = st.session_state.get("live_run")
    if cached_run and cached_run[0] == run_key:
        _, attributes, usage = cached_run
        show_usage(usage, model)
        results_view(analyze(own, rivals, attributes, target))


if __name__ == "__main__":
    main()
