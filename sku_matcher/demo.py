"""Hand-labeled attributes for the synthetic sample catalogs."""

from .matcher import Product

SAMPLE_LABELS = {
    "Dove Intense Repair Shampoo 650 ml": (
        "Dove",
        "Shampoo",
        "Intense Repair",
        1,
        650,
        "ml",
    ),
    "Dove Shampoo Intense Repair 2 x 325 ml Combo": (
        "Dove",
        "Shampoo",
        "Intense Repair",
        2,
        325,
        "ml",
    ),
    "Oatly Barista Oat Drink 1 L": ("Oatly", "Oat Drink", "Barista", 1, 1, "l"),
    "Oatly Oat Drink Barista 1000 ml": ("Oatly", "Oat Drink", "Barista", 1, 1000, "ml"),
    "Twinings English Breakfast Black Tea 200 g": (
        "Twinings",
        "Black Tea",
        "English Breakfast",
        1,
        200,
        "g",
    ),
    "Twinings Black Tea 200 g": ("Twinings", "Black Tea", None, 1, 200, "g"),
    "Nivea Soft Moisturising Cream 200 ml": (
        "Nivea",
        "Moisturising Cream",
        "Soft",
        1,
        200,
        "ml",
    ),
    "Nivea Soft Moisturising Cream 100 ml": (
        "Nivea",
        "Moisturising Cream",
        "Soft",
        1,
        100,
        "ml",
    ),
    "Nivea Men Sensitive Shaving Gel 200 ml": (
        "Nivea Men",
        "Shaving Gel",
        "Sensitive",
        1,
        200,
        "ml",
    ),
    "Nivea Men Deep Shaving Gel 200 ml": (
        "Nivea Men",
        "Shaving Gel",
        "Deep",
        1,
        200,
        "ml",
    ),
}


def example_attributes() -> dict[str, Product]:
    return {
        title: Product(
            brand=brand,
            family=family,
            variant=variant,
            pack_count=count,
            size_per_pack=size,
            unit=unit,
            waist_inches=None,
            inseam_inches=None,
        )
        for title, (brand, family, variant, count, size, unit) in SAMPLE_LABELS.items()
    }
