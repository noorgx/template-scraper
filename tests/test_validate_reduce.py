from conftest import page, ref

from template_scraper.extract import extract
from template_scraper.reduce import reduce_html
from template_scraper.schemas import SCHEMAS
from template_scraper.template import Template
from template_scraper.validate import check


def run(t: Template, site: str, layout: str = "v1"):
    return [extract(page(site, layout, n), t) for n in (1, 2)]


def test_reference_templates_pass():
    for name, kind, site, layout in [
        ("bookshelf-v1", "books", "bookshelf", "v1"),
        ("voltmart-v1", "gadgets", "voltmart", "v1"),
        ("gigguide-v1", "events", "gigguide", "v1"),
    ]:
        assert check(run(ref(name), site, layout), ref(name), SCHEMAS[kind]).ok


def test_old_template_on_redesigned_site_is_flagged():
    t = ref("bookshelf-v1")
    r = check(run(t, "bookshelf", "v2"), t, SCHEMAS["books"])
    assert "item_selector matched nothing on 2 of 2 pages" in r.problems


def test_catches_truncated_text_links_in_text_fields_and_swapped_prices():
    t = ref("bookshelf-v1").model_copy(deep=True)
    t.fields[0].attr = "text"  # truncated link text instead of the title attribute
    assert any("truncated" in p for p in check(run(t, "bookshelf"), t, SCHEMAS["books"]).problems)
    v = ref("voltmart-v1").model_copy(deep=True)
    v.fields[0].attr = "href"
    v.fields[1].selector, v.fields[2].selector = "span.now", "span.was"
    problems = check(run(v, "voltmart"), v, SCHEMAS["gadgets"]).problems
    assert any("holds links" in p for p in problems)
    assert any("sale_price breaks 'sale_price < price'" in p for p in problems)


def test_reducer_keeps_rare_variants_and_shrinks_the_page():
    html = page("voltmart", "v1", 1)
    small = reduce_html(html)
    assert len(small) < len(html) / 2
    assert 'class="was"' in small  # at least one on-sale item kept as an example
    assert "more <div> like the ones above" in small


def test_catches_link_text_in_url_fields_shared_numbers_and_leftover_labels():
    t = ref("pantry-v1").model_copy(deep=True)
    by = {f.name: f for f in t.fields}
    by["url"].attr = "text"
    by["reviews"].regex = None
    by["rating"].regex = None
    by["author"].regex = None
    problems = check(run(t, "pantry"), t, SCHEMAS["recipes"]).problems
    assert any(p.startswith("url is not a link") for p in problems)
    assert any(p.startswith("reviews and rating read the same number") for p in problems)
    assert any("values all start with 'Recipe by'" in p for p in problems)


def test_a_lazy_group_at_the_end_of_a_regex_is_reported():
    from template_scraper.template import FieldRule

    t = ref("bookshelf-v1").model_copy(deep=True)
    t.fields = [FieldRule(name="author", selector="p.by", regex=r"by\s+(.+?)") if f.name == "author" else f for f in t.fields]
    rep = check([[{"title": "A long title", "author": "J"} for _ in range(12)]], t, SCHEMAS["books"])
    assert any("lazy group" in p for p in rep.problems)
    assert any("1 or 2 characters" in p for p in rep.problems)


def test_a_salary_without_its_multiplier_is_reported():
    t = ref("hireboard-v2")
    rows = [
        {
            "title": "Dev",
            "company": "Acme",
            "location": "Oslo",
            "salary_min": 85,
            "salary_max": 120,
            "posted": "2026-01-02",
            "url": "/j/1",
        }
        for _ in range(12)
    ]
    rep = check([rows], t, SCHEMAS["jobs"])
    assert any("salary_min is below 10000" in p and "multiply" in p for p in rep.problems)


def test_attr_takes_one_attribute_name_only():
    import pytest
    from pydantic import ValidationError

    from template_scraper.template import FieldRule

    assert FieldRule(name="url", selector="a", attr="data-sku").attr == "data-sku"
    with pytest.raises(ValidationError):
        FieldRule(name="author", selector="p.author", attr='text.regex "by (.+)"')


def test_a_boolean_with_one_value_everywhere_is_reported():
    rows = [
        {"title": f"Book {i}", "author": "A B", "price": 1.0, "rating": 3, "in_stock": False, "url": f"/b/{i}"} for i in range(12)
    ]
    rep = check([rows], ref("bookshelf-v1"), SCHEMAS["books"])
    assert any("in_stock is False on all 12 items" in p for p in rep.problems)


def test_a_regex_that_stops_mid_value_is_reported():
    from template_scraper import generate as gen
    from template_scraper.template import FieldRule

    t = ref("bookshelf-v1").model_copy(deep=True)
    t.fields = [
        FieldRule(name="author", selector="p.author", regex=r"^by\s+([^ ]+)") if f.name == "author" else f for f in t.fields
    ]
    probs = gen._cut_text(t, page("bookshelf", "v1", 1), SCHEMAS["books"])
    assert probs and "widen the group" in probs[0]
