# Competitive SKU Matcher & Price-Gap Analyzer

Compare competitor listings with your own catalog to see which prices are comparable
and what matching them would do to gross margin.

## Try the sample

Choose **Sample catalogs** and click **Load sample data**. The app uses synthetic prices and
hand-labeled attributes. You do not need an API key.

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

1. Select **Upload CSVs** and enter your OpenAI API key in the sidebar.
2. Upload two UTF-8 CSVs with the columns `sku,title,price,currency`. Add `cost` to your
   own catalog to calculate margin. Price and cost refer to the full sellable pack.
3. Use the same currency and tax basis across both catalogs. Supply up to 200 rows per file.
   The sample CSVs in the repo show the format.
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
grams and applies these rules.

| Result | Rule |
| --- | --- |
| Exact match | Brand, family, variant, count, and size per container agree. |
| Comparable pack | Product identity agrees, and the pack differs on a shared measurement basis. |
| Manual review | A candidate shares a brand or family, with insufficient or incompatible details to price it. |
| No match | No competitor candidate meets the comparison or review rules. |

These are title-based candidates. Review matches before repricing, especially when titles leave
out product details. Different wording can cause missed matches. The app supports weight
and volume and compares all candidate listings supplied in the two files.

## Pricing formulas

- **Price per 100** = shelf price × 100 ÷ total pack size in ml or g.
- **Competitor gap** = (competitor normalized price ÷ own normalized price − 1) × 100.
- **Own price at parity** = competitor price × own pack size ÷ competitor pack size.
- **Gross margin at parity** = (own price at parity − own pack cost) ÷ own price at parity × 100.

Python uses decimal arithmetic and rounds for display and export. The risk flag uses
the unrounded gross margin. A pack cost above the parity price is flagged as below cost
before the app checks the target margin. Gross margin here covers only the supplied cost.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check .
```

Tests cover hand-calculated pricing, CSV validation, ambiguous matches, export safety,
model responses with a mocked client, and the Streamlit sample flow.
