from conftest import page, ref, truth

from template_scraper.extract import convert, extract, map_value
from template_scraper.template import FieldRule


def rule(**kw):
    return FieldRule(name="x", selector="", **kw)


def test_reference_templates_match_truth_on_every_layout():
    for name, site, layout in [
        ("bookshelf-v1", "bookshelf", "v1"),
        ("voltmart-v2", "voltmart", "v2"),
        ("hireboard-v2", "hireboard", "v2"),
    ]:
        assert extract(page(site, layout, 7), ref(name)) == truth(site, 7)


def test_comma_selector_falls_back_in_document_order():
    # On sale: span.was comes first (the regular price); otherwise span.now.
    rows = extract(page("voltmart", "v1", 1), ref("voltmart-v1"))
    for r, t in zip(rows, truth("voltmart", 1), strict=True):
        assert (r["price"], r["sale_price"]) == (t["price"], t["sale_price"])


def test_regex_keeps_first_group_that_matched_text():
    # An optional group that matched nothing is skipped: the number group is used.
    assert (
        convert(
            "$125,000 - $140,000 a year",
            rule(regex=r"(USD )?\$(\d[\d,]*)", type="integer"),
        )
        == 125000
    )


def test_map_exact_then_whole_word_in_template_order():
    m = {"One": "1", "Three": "3"}
    assert map_value("Three", m) == "3"
    assert map_value("star-rating Three", m) == "3"
    assert map_value("Thirty", m) == "Thirty"


def test_numbers_dates_booleans():
    assert convert("$ 577 .47", rule(type="number")) == 577.47
    assert convert("120k to 150k", rule(regex=r"(\d+)k to", type="integer", multiply=1000)) == 120000
    assert convert("Mon 15 March 2027", rule(type="date", date_format="%a %d %B %Y")) == "2027-03-15"
    assert convert("2026-12-01T10:00", rule(type="date")) == "2026-12-01"
    assert convert("Sold out", rule(type="boolean", true_values=["Available"])) is False
    assert convert(None, rule(type="boolean", true_values=["Available"])) is False
    assert convert(None, rule(type="integer")) is None
