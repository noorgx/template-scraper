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
