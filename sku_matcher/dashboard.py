"""Overview chart and selected listing comparison for the public snapshot."""

from decimal import Decimal

import altair as alt
import pandas as pd
import streamlit as st

from .matcher import Status

FEATURED_PAIR = ("ZA-002", "AZ-002")
COLORS = ("#176e77", "#a45937")

DASHBOARD_CSS = """
<style>
    .block-container {max-width: 88rem; padding: 2.6rem 2.8rem 3rem;}
    .sku-header {
        display: flex; flex-wrap: wrap; justify-content: space-between;
        align-items: end; gap: 1rem 2rem; padding: 1.9rem 2.1rem;
        margin-bottom: .35rem; border-radius: 1rem;
        background: #142c39; color: #fff;
    }
    .sku-header h1 {
        margin: 0; padding: 0; color: #fff;
        font-size: clamp(1.65rem, 3.2vw, 2.45rem); letter-spacing: -.045em;
    }
    .sku-header p {margin: .45rem 0 0; color: #d6e4e9; font-size: .94rem;}
    .sku-header .sku-actions {
        display: flex; flex-wrap: wrap; gap: .65rem 1.3rem;
        align-items: center;
    }
    .sku-header .sku-region {
        font-size: .82rem; color: #d6e4e9; white-space: nowrap;
    }
    .sku-header .sku-help-link {
        display: inline-block; padding: .5rem .75rem; border: 1px solid #8ca5b0;
        border-radius: .5rem; color: #fff; text-decoration: none; font-size: .88rem;
    }
    .sku-header .sku-help-link:hover, .sku-header .sku-help-link:focus-visible {
        color: #fff; background: #294956;
    }
    .st-key-summary [data-testid="stMetric"] {min-height: 6.8rem;}
    .st-key-view button[aria-pressed="true"] {
        background: #e6f2f3; color: #175b63; border-color: #39828a;
    }
    [data-testid="stMetricValue"] {font-weight: 650; letter-spacing: -.04em;}
    .st-key-gap-filters [data-testid="stWidgetLabel"] p {font-size: .82rem;}
    .st-key-featured-match h3, .st-key-gap-chart h3 {letter-spacing: -.025em;}
    @media (max-width: 640px) {
        .block-container {padding: 2.7rem 1rem 2rem;}
        .sku-header {padding: 1.3rem;}
    }
</style>
"""


def header(public: bool, *, help_page: bool = False) -> None:
    subtitle = (
        "Amazon and Zalando · Women’s perfume and jeans"
        if public
        else "Compare competitor prices and see what matching them would do to gross margin."
    )
    snapshot = (
        '<div class="sku-region">Germany · EUR<br>Snapshot · 31 Dec 2026</div>'
        if public
        else ""
    )
    destination = "?page=overview" if help_page else "?page=help"
    label = "Back to dashboard" if help_page else "About &amp; how to use"
    contact = '<a class="sku-help-link" href="#contact">Contact</a>' if public else ""
    st.html(DASHBOARD_CSS)
    st.html(
        f'<div class="sku-header"><div><h1>Competitive SKU Matcher</h1>'
        f'<p>{subtitle}</p></div><div class="sku-actions">{snapshot}'
        f'<a class="sku-help-link" href="{destination}">{label}</a>{contact}</div></div>'
    )


def public_summary(rows: list[dict], own_count: int, rival_count: int) -> None:
    priced = [row for row in rows if row.get("Competitor gap %") is not None]
    matched = len({row["Own SKU"] for row in priced})
    coverage = matched / own_count
    with st.container(key="summary"):
        listings, catalog, pairs, margin = st.columns(4)
        listings.metric("Public listings", f"{own_count + rival_count:,}", border=True)
        catalog.metric(
            "Zalando match coverage",
            f"{coverage:.0%}",
            help=f"{matched} of {own_count} Zalando SKUs have a priced comparison.",
            border=True,
        )
        pairs.metric("Priced comparisons", f"{len(priced):,}", border=True)
        margin.metric(
            "Gross margin",
            "Unavailable",
            help="Public listings do not include retailer cost. Try the Margin walkthrough.",
            border=True,
        )


def chart_label(row: dict, sources: dict[str, dict[str, str]]) -> str:
    own = sources[row["Own SKU"]]
    competitor = sources[row["Competitor SKU"]]
    if own["category"] == "Jeans":
        return f"{own['variant']} · W{own['waist_inches']} L{own['inseam_inches']}"
    size = own["size_ml"]
    if size != competitor["size_ml"]:
        size += f" vs {competitor['size_ml']}"
    return f"{own['family']} · {size} ml"


def price_gap_chart(
    rows: list[dict], match_type: str, sources: dict[str, dict[str, str]]
) -> None:
    chart_rows = [
        {
            "Pair": chart_label(row, sources),
            "Product": row["Own listing"],
            "Amazon listing": row["Competitor listing"],
            "Gap": float(row["Competitor gap %"]),
            "Retailer": "Amazon lower"
            if row["Competitor gap %"] < 0
            else "Zalando lower"
            if row["Competitor gap %"] > 0
            else "Equal price",
        }
        for row in rows
        if row.get("Competitor gap %") is not None
        and (match_type == "All priced matches" or row["Status"] == match_type)
    ]
    if not chart_rows:
        st.info("No priced comparisons match these filters.")
        return

    data = pd.DataFrame(chart_rows).sort_values("Gap", kind="stable")
    height = max(166, 24 * len(data))
    bars = (
        alt.Chart(data)
        .mark_bar(size=11, cornerRadius=3)
        .encode(
            x=alt.X(
                "Gap:Q",
                title="Amazon price gap (%)",
                axis=alt.Axis(grid=True, tickCount=6),
            ),
            y=alt.Y(
                "Pair:N",
                sort=data["Pair"].tolist(),
                title=None,
                axis=alt.Axis(
                    labelLimit=180,
                    labelOverlap=False,
                    ticks=False,
                    domain=False,
                    labelPadding=8,
                ),
            ),
            color=alt.Color(
                "Retailer:N",
                scale=alt.Scale(
                    domain=["Amazon lower", "Zalando lower", "Equal price"],
                    range=[*COLORS, "#6a7b83"],
                ),
                legend=alt.Legend(title=None, orient="top"),
            ),
            tooltip=[
                alt.Tooltip("Product:N", title="Zalando"),
                alt.Tooltip("Amazon listing:N", title="Amazon"),
                alt.Tooltip("Gap:Q", title="Amazon gap (%)", format="+.2f"),
            ],
        )
    )
    zero = (
        alt.Chart(pd.DataFrame({"Zero": [0]}))
        .mark_rule(color="#758993")
        .encode(x="Zero:Q")
    )
    st.altair_chart(
        (bars + zero).properties(height=height).configure_view(stroke=None),
        width="stretch",
        height=height + 64,
        alt="Normalized Amazon price gap by product. Negative values mean Amazon is cheaper.",
    )


def featured_match(rows: list[dict], sources: dict[str, dict[str, str]]) -> None:
    row = next(
        (
            row
            for row in rows
            if (row["Own SKU"], row.get("Competitor SKU")) == FEATURED_PAIR
        ),
        None,
    )
    if row is None:
        return
    with st.container(border=True, key="featured-match"):
        st.subheader("Featured comparison")
        st.markdown("**Lancôme La Vie Est Belle · 50 ml Eau de Parfum**")
        left, right = st.columns(2)
        with left:
            st.metric("Zalando", f"€{row['Own price']:.2f}")
            st.caption(f"€{row['Own per basis']:.2f} per 100 ml")
            st.link_button("Zalando source", sources[row["Own SKU"]]["source_url"])
        with right:
            st.metric("Amazon", f"€{row['Competitor price']:.2f}")
            st.caption(f"€{row['Competitor per basis']:.2f} per 100 ml")
            st.link_button(
                "Amazon source", sources[row["Competitor SKU"]]["source_url"]
            )
        gap = Decimal(row["Competitor gap %"])
        direction = "lower" if gap < 0 else "higher"
        price_difference = (
            f"Amazon is {abs(gap):.2f}% {direction}." if gap else "Prices are equal."
        )
        st.info(price_difference)
        st.caption("Exact match · Same fragrance, concentration, and bottle size.")


def public_overview(
    rows: list[dict],
    own_count: int,
    rival_count: int,
    sources: dict[str, dict[str, str]],
) -> list[dict]:
    public_summary(rows, own_count, rival_count)
    chart, featured = st.columns([1.25, 1], gap="medium")
    with chart, st.container(border=True, key="gap-chart"):
        st.subheader("Price gaps")
        with st.container(key="gap-filters"):
            category_col, type_col = st.columns(2)
            category = category_col.selectbox(
                "Category", ["All categories", "Perfume", "Jeans"]
            )
            match_type = type_col.selectbox(
                "Chart matches",
                [Status.EXACT.value, "All priced matches", Status.COMPARABLE.value],
            )
        filtered = [
            row
            for row in rows
            if category == "All categories"
            or sources[row["Own SKU"]]["category"] == category
        ]
        price_gap_chart(filtered, match_type, sources)
    with featured:
        featured_match(rows, sources)
    return filtered
