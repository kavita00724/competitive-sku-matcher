"""Competitive SKU Matcher Streamlit entry point."""

from decimal import Decimal

import pandas as pd
import streamlit as st
from openai import OpenAI

from .dashboard import header, public_overview
from .demo import example_attributes
from .extraction import RATES, ExtractionError, Usage, extract
from .matcher import CatalogError, Status, analyze, export_csv, read_catalog
from .retail_demo import (
    AMAZON_CATALOG,
    OWN_SAMPLE,
    RIVAL_SAMPLE,
    ZALANDO_CATALOG,
    retail_attributes,
    retail_records,
)

PACK_VERDICTS = {Status.EXACT.value, Status.COMPARABLE.value}


def show_usage(usage: Usage, model: str) -> None:
    cost = usage.estimate(model)
    qualifier = "Reported usage" if usage.unreported else "API usage"
    st.caption(
        f"{qualifier} · {usage.input:,} input tokens ({usage.cached:,} cached) · "
        f"{usage.output:,} output tokens · estimated cost US${cost:.6f}"
    )


def results_view(rows: list[dict], *, public: bool = False) -> None:
    if not public:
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
    choices = [status.value for status in Status]
    search_col, status_col = st.columns([1, 1.5])
    query = (
        search_col.text_input("Search listings", placeholder="Product name or SKU")
        .strip()
        .casefold()
    )
    selected = status_col.multiselect("Match status", choices, default=choices)
    filtered = [
        row
        for row in rows
        if row["Status"] in selected
        and any(
            query in str(row.get(field, "")).casefold()
            for field in (
                "Own listing",
                "Competitor listing",
                "Own SKU",
                "Competitor SKU",
            )
        )
    ]
    if not filtered:
        st.info("No listings match these filters.")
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
        "Own listing",
        "Status",
        "Competitor gap %",
        "Own price",
        "Competitor price",
        "Competitor listing",
        "Basis",
        "Own per basis",
        "Competitor per basis",
        "Own price at parity",
        "Reason",
        "Own SKU",
        "Competitor SKU",
        "Currency",
    ]
    if not public:
        order[3:3] = ["Margin at parity %", "Margin risk", "Current margin %"]
    labels = {
        "Own listing": st.column_config.TextColumn(
            "Zalando listing" if public else "Your listing", width="large"
        ),
        "Competitor listing": st.column_config.TextColumn(
            "Amazon listing" if public else "Competitor listing", width="large"
        ),
    }
    if public:
        labels.update(
            {
                "Competitor gap %": st.column_config.NumberColumn(
                    "Amazon gap", format="%.2f%%"
                ),
                "Own price": st.column_config.NumberColumn(
                    "Zalando price", format="€%.2f"
                ),
                "Competitor price": st.column_config.NumberColumn(
                    "Amazon price", format="€%.2f"
                ),
            }
        )
    st.dataframe(
        frame,
        hide_index=True,
        column_order=[column for column in order if column in frame],
        column_config={
            column: st.column_config.NumberColumn(
                column,
                format="%.4f" if "per basis" in column else "%.2f",
            )
            for column in number_columns
            if column in frame
        }
        | labels,
        width="stretch",
    )
    st.download_button(
        "Download filtered CSV",
        export_csv(filtered),
        "sku-price-gaps.csv",
        "text/csv",
        on_click="ignore",
    )


def show_public_sample() -> None:
    records = retail_records()
    own = read_catalog(ZALANDO_CATALOG.read_bytes(), own=True)
    rivals = read_catalog(AMAZON_CATALOG.read_bytes(), own=False)
    rows = analyze(own, rivals, retail_attributes(records), Decimal(25))
    filtered = public_overview(rows, len(own), len(rivals), records)
    results_view(filtered, public=True)
    with st.expander("Source catalogs"):
        st.caption(
            "The CSVs include retailer URLs and notes on how each price was observed."
        )
        left, right = st.columns(2)
        left.download_button(
            "Download Zalando listings",
            ZALANDO_CATALOG.read_bytes(),
            ZALANDO_CATALOG.name,
            "text/csv",
            on_click="ignore",
        )
        right.download_button(
            "Download Amazon listings",
            AMAZON_CATALOG.read_bytes(),
            AMAZON_CATALOG.name,
            "text/csv",
            on_click="ignore",
        )
    with st.container(border=True):
        st.subheader("Contact", anchor="contact")
        st.markdown(
            """
Developed by **Kavita Kumari**

[kavita00724@gmail.com](mailto:kavita00724@gmail.com) ·
[LinkedIn](https://www.linkedin.com/in/kavita-kumari-691b90167/) ·
[GitHub](https://github.com/kavita00724)
"""
        )


def show_help() -> None:
    st.subheader("About & how to use")
    st.markdown(
        """
### What this tool does

Competitive SKU Matcher compares your product catalog with a competitor’s catalog.
It shows which listings refer to the same product, where prices differ, and what
matching the competitor’s price would do to your gross margin.

### What you can compare

- **Packaged products sold by weight or volume.** Compare products such as shampoo,
  drinks, and packaged foods per 100 ml or 100 g. When the product and variant agree,
  the app can compare different pack sizes and multipacks using their total quantity.
- **Single pairs of jeans.** Compare prices per pair when the style, wash, waist,
  and inseam match.

The built-in market overview uses Amazon and Zalando listings for perfume and jeans.
Those are examples. Upload your own catalogs to compare other supported products.

### Inputs

- **Built-in samples.** The market overview uses public retailer listings. The margin
  walkthrough uses sample prices and costs. Both open without an API key.
- **Your catalogs.** Upload one CSV for your products and one for your competitor.
  Each file needs `sku`, `title`, `price`, and `currency`. Add `cost` to your catalog
  for margin analysis. Use the same currency and tax basis in both files.
- **Live extraction.** Choose an OpenAI model and enter your API key in the sidebar.
  The model reads listing titles to extract details such as brand, variant, size, and
  pack count. Python applies the matching rules and calculates prices and margins.

### Outputs

- **Match results.** Each result shows whether the listings are an exact match,
  comparable packs, need manual review, or have no match. Check listings marked for
  review before relying on them for a pricing decision.
- **Price comparison.** See both shelf prices, the normalized prices, the percentage
  gap, and the shelf price needed to match the competitor on the same quantity basis.
  A negative gap means the competitor is cheaper on that basis.
- **Margin analysis.** If you supply cost, compare your current gross margin with the
  margin at the matching price. The app flags prices below cost or below your target
  margin.
- **Export and API usage.** Download the filtered results as a CSV. Live runs also
  show token usage and estimated API cost.

### How to use it

1. **Market overview.** Explore 100 Amazon and Zalando listings without an API key.
   Filter by category or match status, check the sources for the featured comparison,
   and download the filtered results. These are snapshot prices.
2. **Margin walkthrough.** Move the target margin slider and check **Margin risk**
   to see which SKUs fall below target at the competitor’s price. The walkthrough
   uses synthetic costs. Public listings have no cost data.
3. **Upload catalogs.** Add both CSVs, choose a model, enter your API key, and click
   **Analyze listings**. Search and filter the results before exporting.
"""
    )


def main() -> None:
    st.set_page_config(page_title="Competitive SKU Matcher", layout="wide")
    if st.query_params.get("page") == "help":
        header(public=False, help_page=True)
        show_help()
        return

    modes = ("Market overview", "Margin walkthrough", "Upload catalogs")
    mode = st.session_state.get("view") or modes[0]
    header(public=mode == modes[0])
    mode = (
        st.segmented_control(
            "View", modes, default=modes[0], key="view", label_visibility="collapsed"
        )
        or modes[0]
    )

    if mode == modes[0]:
        show_public_sample()
        return

    if mode == "Margin walkthrough":
        st.subheader("Gross margin at a competitor’s price")
        st.caption("This walkthrough uses sample prices and synthetic costs.")
        target = Decimal(st.slider("Target gross margin (%)", 0, 100, 25))
        own = read_catalog(OWN_SAMPLE.read_bytes(), own=True)
        rivals = read_catalog(RIVAL_SAMPLE.read_bytes(), own=False)
        results_view(analyze(own, rivals, example_attributes(), target))
        return

    with st.sidebar:
        model = st.selectbox("OpenAI model", list(RATES))
        api_key = st.text_input("OpenAI API key", type="password")
        st.caption(
            "Only product titles are sent to OpenAI. Your prices and costs stay in the app."
        )
        st.link_button(
            "OpenAI pricing", "https://developers.openai.com/api/docs/pricing"
        )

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
        target = Decimal(25)
        if any(item.cost is not None for item in own):
            target = Decimal(st.slider("Target gross margin (%)", 0, 100, 25))
        results_view(analyze(own, rivals, attributes, target))
