# Competitive SKU Matcher & Price-Gap Analyzer

Compare competitor listings with your own catalog to see which prices are comparable
and what matching them would do to gross margin.

[Open the live Streamlit demo](https://competitive-sku-matcher.streamlit.app/)

## Try the sample

The app opens on **Market overview**. Both sample views use hand-labeled product
attributes and run without an API key.

Select **About & how to use** in the header for an in-app guide to all three views.

- **Market overview** compares 50 public listings from each German storefront
  across women's perfumes and jeans. Prices were observed on 31 December 2026 and may change.
  A size variant counts as one listing. Source URLs and observation notes are included in
  [the Zalando CSV](data/zalando_women.csv) and [the Amazon CSV](data/amazon_women.csv).
- The public dataset uses Zalando as the retailer side and Amazon as the comparison side.
  It uses listed prices, excluding delivery, and leaves margin blank because product costs
  are unavailable. Filter price gaps by category and match type or inspect the featured
  Lancôme comparison. Amazon search-card rows can lack waist, inseam, or pack size. The app
  only prices matches that have the required attributes. Source URLs can point to a product
  page, an offer selector, or the search results where the price was observed.
- **Margin walkthrough** uses synthetic prices and costs to show the effect of price matching.

The sample compares a 650 ml bottle sold for €6.50 with a competitor's two-pack of 325 ml
bottles sold for €5.20. That is €1.00 versus €0.80 per 100 ml. At a pack cost of €4.20,
matching the competitor would yield a 19.23% gross margin, below a 25% target.

## Run locally

Use Python 3.13.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

To deploy with Streamlit Community Cloud, choose this repository and set the entry point to
`app.py`. The sample works without deployment secrets.

## Analyze your own catalog

1. Select **Upload catalogs** and enter your OpenAI API key in the sidebar.
2. Upload two UTF-8 CSVs with the columns `sku,title,price,currency`. Add `cost` to your
   own catalog to calculate margin. Price and cost refer to the full sellable pack.
3. Use the same currency and tax basis across both catalogs. Supply up to 200 rows per file.
   The sample CSVs in [data/](data/) show the format.
4. Pick a model and run the analysis. Set your target gross margin, filter by match status,
   and download the filtered results.

The app sends listing titles to OpenAI with numeric row IDs. It keeps prices and costs in
the Streamlit session. Use live mode only with titles you can share with OpenAI. The key
is held in the password widget for the current session and is never written to a file by
the app.

Live mode displays estimated USD cost based on reported input, cached input, and output
tokens and OpenAI's published standard short-context rates. Billing may differ.
[OpenAI API pricing](https://developers.openai.com/api/docs/pricing)

## How matching works

OpenAI Structured Outputs extract brand, product family, variant, pack count, and size.
Pydantic validates the response. Python normalizes liters and kilograms to milliliters and
grams. For jeans, it requires the same style, wash, waist, and inseam, and compares
the price per pair.

| Result | Rule |
| --- | --- |
| Exact match | Pack configuration agrees, or jeans style, wash, waist, and inseam agree. |
| Comparable pack | Product identity agrees, and the pack differs on a shared measurement basis. |
| Manual review | A candidate shares a brand or family, with insufficient or incompatible details to price it. |
| No match | No competitor candidate meets the comparison or review rules. |

These are title-based candidates. Review matches before repricing, especially when titles leave
out product details. Different wording can cause missed matches. The app supports weight, volume, and single pairs of jeans. It compares all candidate
listings supplied in the two files.

## Pricing formulas

- **Price per 100** = shelf price × 100 ÷ total pack size in ml or g.
- **Price per pair** = shelf price for one pair of jeans.
- **Competitor gap** = (competitor normalized price ÷ own normalized price − 1) × 100.
- **Own price at parity** = competitor price × own pack size ÷ competitor pack size.
- **Gross margin at parity** = (own price at parity − own pack cost) ÷ own price at parity × 100.

Python uses decimal arithmetic and rounds for display and export. The risk flag uses
the unrounded gross margin. A pack cost above the parity price is flagged as below cost
before the app checks the target margin. Gross margin here covers only the supplied cost.

## Repository layout

| Path | Purpose |
| --- | --- |
| `app.py` | Streamlit entry point |
| `sku_matcher/` | Dashboard, sample loaders, OpenAI integration, and matching and pricing rules |
| `data/` | Public listing snapshots and sample CSVs |
| `tests/` | Matching, pricing, extraction, and Streamlit regression tests |

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check .
```

Tests cover hand-calculated pricing, CSV validation, ambiguous matches, export safety,
model responses with a mocked client, and the Streamlit sample flow.
