"""Generates the test web: 6 invented sites, 25 listing pages x 20 items each, ground truth per page.
Three sites also get a second layout (same data, new markup) to test drift detection and repair;
one site renders its items with JavaScript. Run: uv run python scripts/generate_sites.py
"""

import json
import random
from datetime import date, timedelta
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "corpus" / "sites"
PAGES, PER_PAGE = 25, 20
rng = random.Random(20261216)

ADJ = [
    "Quiet",
    "Northern",
    "Silver",
    "Hidden",
    "Lost",
    "Bright",
    "Last",
    "Winter",
    "Paper",
    "Salt",
    "Iron",
    "Golden",
    "Little",
    "Open",
    "Far",
]
NOUN = [
    "Harbor",
    "Garden",
    "River",
    "Signal",
    "Archive",
    "Lantern",
    "Orchard",
    "Compass",
    "Meadow",
    "Atlas",
    "Bridge",
    "Ember",
    "Voyage",
    "Canyon",
    "Ledger",
]
FIRST = [
    "Ana",
    "Ben",
    "Chen",
    "Dara",
    "Eli",
    "Femi",
    "Gita",
    "Hugo",
    "Iris",
    "Jon",
    "Kai",
    "Lena",
    "Milo",
    "Nia",
    "Omar",
    "Priya",
    "Rosa",
    "Sam",
    "Tara",
    "Uma",
]
LAST = [
    "Okafor",
    "Lindqvist",
    "Moreau",
    "Tanaka",
    "Haddad",
    "Novak",
    "Reyes",
    "Byrne",
    "Kowalski",
    "Mensah",
    "Larsen",
    "Aziz",
    "Ferreira",
    "Quinn",
    "Patel",
]
CITIES = [
    "Austin",
    "Denver",
    "Leeds",
    "Porto",
    "Lyon",
    "Kraków",
    "Osaka",
    "Halifax",
    "Tallinn",
    "Ghent",
    "Cork",
    "Bilbao",
]
COMPANIES = [
    "Brightloop",
    "Kelpworks",
    "Northbeam",
    "Quarry Labs",
    "Tidewater",
    "Copperfield",
    "Lumenfold",
    "Stackyard",
    "Pinecrest",
    "Driftmark",
]
ROLES = [
    "Backend Engineer",
    "Data Analyst",
    "Product Designer",
    "Site Reliability Engineer",
    "QA Engineer",
    "Engineering Manager",
    "Frontend Developer",
    "Data Engineer",
]
BRANDS = ["Voltra", "Nimbus", "Corax", "Lumio", "Strata", "Pellet"]
GADGETS = [
    "Wireless Earbuds",
    "4K Monitor",
    "Mechanical Keyboard",
    "USB-C Hub",
    "Webcam",
    "Portable SSD",
    "Smart Speaker",
    "Router",
]
VENUES = [
    "The Foundry",
    "Hall 9",
    "Riverside Arena",
    "Union Chapel",
    "Glasshouse",
    "Old Mill",
]
DISHES = [
    "Lentil Soup",
    "Miso Salmon",
    "Shakshuka",
    "Pad See Ew",
    "Mushroom Risotto",
    "Chickpea Curry",
    "Focaccia",
    "Banana Bread",
]


def title():
    return f"The {rng.choice(ADJ)} {rng.choice(NOUN)}"


def person():
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def money(lo, hi):
    return round(rng.uniform(lo, hi), 2)


def records(kind, page):
    out = []
    for i in range(PER_PAGE):
        n = (page - 1) * PER_PAGE + i + 1
        if kind == "books":
            out.append(
                {
                    "title": f"{title()} {n}",
                    "author": person(),
                    "price": money(6, 48),
                    "rating": rng.randint(1, 5),
                    "in_stock": rng.random() > 0.2,
                    "url": f"/books/item-{n}.html",
                }
            )
        elif kind == "jobs":
            lo = rng.randrange(50, 140, 5) * 1000
            out.append(
                {
                    "title": rng.choice(ROLES),
                    "company": rng.choice(COMPANIES),
                    "location": rng.choice(CITIES),
                    "salary_min": lo,
                    "salary_max": lo + rng.randrange(10, 50, 5) * 1000,
                    "posted": (date(2026, 12, 15) - timedelta(days=rng.randint(0, 40))).isoformat(),
                    "url": f"/jobs/job-{n}.html",
                }
            )
        elif kind == "realty":
            out.append(
                {
                    "address": f"{rng.randint(1, 999)} {rng.choice(NOUN)} Street, {rng.choice(CITIES)}",
                    "price": rng.randrange(180, 1500, 5) * 1000,
                    "beds": rng.randint(1, 6),
                    "baths": rng.randint(1, 4),
                    "sqft": rng.randrange(450, 4200, 10),
                    "url": f"/realty/home-{n}.html",
                }
            )
        elif kind == "gadgets":
            price = money(19, 899)
            sale = round(price * rng.choice([0.8, 0.85, 0.9]), 2) if rng.random() < 0.35 else None
            out.append(
                {
                    "name": f"{rng.choice(BRANDS)} {rng.choice(GADGETS)} {rng.choice(['S', 'Pro', 'Max', 'Mini', 'X'])}",
                    "price": price,
                    "sale_price": sale,
                    "sku": f"{rng.choice('ABCDEFGH')}{rng.randint(10000, 99999)}",
                    "stock": rng.randint(0, 250),
                    "url": f"/gadgets/p-{n}.html",
                }
            )
        elif kind == "events":
            d = date(2027, 1, 10) + timedelta(days=rng.randint(0, 200))
            out.append(
                {
                    "name": f"{rng.choice(ADJ)} {rng.choice(['Sessions', 'Live', 'Festival', 'Nights', 'Summit'])} {n}",
                    "date": d.isoformat(),
                    "venue": rng.choice(VENUES),
                    "city": rng.choice(CITIES),
                    "price": money(12, 140),
                    "url": f"/events/e-{n}.html",
                }
            )
        elif kind == "recipes":
            out.append(
                {
                    "title": f"{rng.choice(DISHES)} No. {n}",
                    "author": person(),
                    "minutes": rng.randrange(10, 150, 5),
                    "rating": round(rng.uniform(3.0, 5.0), 1),
                    "reviews": rng.randint(0, 900),
                    "url": f"/recipes/r-{n}.html",
                }
            )
    return out


def page_shell(site, page, body, head_extra=""):
    nav = f'<a class="next" href="page-{page + 1}.html">Next</a>' if page < PAGES else ""
    prev = f'<a class="prev" href="page-{page - 1}.html">Previous</a>' if page > 1 else ""
    return (
        f'<!doctype html><html><head><meta charset="utf-8"><title>{site} page {page}</title>'
        f'<link rel="stylesheet" href="/static/site.css">{head_extra}</head><body>'
        f'<header class="top"><a href="/">Home</a><nav><a href="#">Deals</a><a href="#">Help</a></nav></header>'
        f'<main>{body}</main><footer class="pager">{prev} <span>Page {page} of {PAGES}</span> {nav}</footer>'
        f'<aside class="promo">Sign up for our newsletter and get 10% off.</aside></body></html>'
    )


def stars(n):
    return ["Zero", "One", "Two", "Three", "Four", "Five"][n]


# ---- layout renderers: (site, layout) -> html for one page ----
def books_v1(r):
    items = "".join(
        f'<article class="product_pod"><h3><a href="{x["url"]}" title="{escape(x["title"])}">{escape(x["title"][:22])}...</a></h3>'
        f'<p class="author">by {escape(x["author"])}</p><p class="star-rating {stars(x["rating"])}"></p>'
        f'<div class="product_price"><p class="price_color">£{x["price"]:.2f}</p>'
        f'<p class="instock availability">{"In stock" if x["in_stock"] else "Out of stock"}</p></div></article>'
        for x in r
    )
    return f'<h1>All books</h1><section><ol class="row">{items}</ol></section>'


def books_v2(r):
    # Redesign: table layout, new class names, rating as a number in a data attribute.
    rows = "".join(
        f'<tr class="bk-row" data-rating="{x["rating"]}"><td class="bk-title"><a href="{x["url"]}">{escape(x["title"])}</a>'
        f'<div class="bk-by">{escape(x["author"])}</div></td><td class="bk-cost">GBP {x["price"]:.2f}</td>'
        f'<td class="bk-stock">{"Available" if x["in_stock"] else "Sold out"}</td></tr>'
        for x in r
    )
    return f'<h1>Catalogue</h1><table class="bk-table"><thead><tr><th>Book</th><th>Price</th><th>Stock</th></tr></thead><tbody>{rows}</tbody></table>'


def jobs_v1(r):
    items = "".join(
        f'<div class="job-card"><h2 class="job-title"><a href="{x["url"]}">{x["title"]}</a></h2>'
        f'<div class="meta"><span class="company">{x["company"]}</span> · <span class="loc">{x["location"]}</span></div>'
        f'<div class="salary">${x["salary_min"]:,} - ${x["salary_max"]:,} a year</div>'
        f'<time datetime="{x["posted"]}">Posted {x["posted"]}</time></div>'
        for x in r
    )
    return f'<h1>Open roles</h1><div class="jobs">{items}</div>'


def jobs_v2(r):
    items = "".join(
        f'<li data-job data-company="{x["company"]}" data-city="{x["location"]}"><a class="role" href="{x["url"]}">{x["title"]}</a>'
        f'<p class="pay">{x["salary_min"] // 1000}k to {x["salary_max"] // 1000}k USD</p>'
        f'<p class="when">{date.fromisoformat(x["posted"]).strftime("%d %b %Y")}</p></li>'
        for x in r
    )
    return f'<h1>Careers</h1><ul class="listing">{items}</ul>'


def realty_js(r):
    # Items arrive as JSON and are rendered by script: raw HTML has no listings.
    data = json.dumps(r)
    script = (
        "<script>const homes=" + data + ";document.getElementById('homes').innerHTML=homes.map(h=>"
        '`<div class="home"><a class="addr" href="${h.url}">${h.address}</a><span class="price">$${h.price.toLocaleString(\'en-US\')}</span>'
        '<ul class="facts"><li class="beds">${h.beds} bd</li><li class="baths">${h.baths} ba</li><li class="sqft">${h.sqft.toLocaleString(\'en-US\')} sqft</li></ul></div>`).join(\'\');</script>'
    )
    return f'<h1>Homes for sale</h1><div id="homes"><p class="loading">Loading listings...</p></div>{script}'


def gadgets_v1(r):
    items = "".join(
        f'<div class="product" data-sku="{x["sku"]}"><a class="name" href="{x["url"]}">{x["name"]}</a>'
        + (
            f'<span class="was">${x["price"]:.2f}</span><span class="now">${x["sale_price"]:.2f}</span>'
            if x["sale_price"]
            else f'<span class="now">${x["price"]:.2f}</span>'
        )
        + f'<span class="stock">{x["stock"]} in stock</span></div>'
        for x in r
    )
    return f'<h1>Electronics</h1><div class="grid">{items}</div>'


def gadgets_v2(r):
    def price_html(v, cls):
        d, c = f"{v:.2f}".split(".")
        return f'<span class="{cls}"><sup>$</sup><b>{d}</b><sup>.{c}</sup></span>'

    items = "".join(
        f'<section class="tile"><h3><a href="{x["url"]}">{x["name"]}</a></h3><small class="code">SKU {x["sku"]}</small>'
        + (
            price_html(x["sale_price"], "deal") + price_html(x["price"], "list")
            if x["sale_price"]
            else price_html(x["price"], "list")
        )
        + f'<em class="qty">Only {x["stock"]} left</em></section>'
        for x in r
    )
    return f'<h1>Shop</h1><div class="tiles">{items}</div>'


def events_v1(r):
    items = "".join(
        f'<li class="event"><a href="{x["url"]}"><strong>{x["name"]}</strong></a><span class="when">{date.fromisoformat(x["date"]).strftime("%a %d %B %Y")}</span>'
        f'<span class="where">{x["venue"]}, {x["city"]}</span><span class="from">From ${x["price"]:.2f}</span></li>'
        for x in r
    )
    return f'<h1>Upcoming events</h1><ul class="events">{items}</ul>'


def recipes_v1(r):
    items = "".join(
        f'<div class="recipe-card"><a href="{x["url"]}"><img alt="" src="/static/dish.png"><h4>{x["title"]}</h4></a>'
        f'<p class="by">Recipe by {x["author"]}</p><p class="time">{x["minutes"]} min</p>'
        f'<p class="score">{x["rating"]} stars ({x["reviews"]} reviews)</p></div>'
        for x in r
    )
    return f'<h1>Recipes</h1><div class="recipes">{items}</div>'


SITES = {
    "bookshelf": ("books", {"v1": books_v1, "v2": books_v2}),
    "hireboard": ("jobs", {"v1": jobs_v1, "v2": jobs_v2}),
    "homefinder": ("realty", {"v1": realty_js}),
    "voltmart": ("gadgets", {"v1": gadgets_v1, "v2": gadgets_v2}),
    "gigguide": ("events", {"v1": events_v1}),
    "pantry": ("recipes", {"v1": recipes_v1}),
}


def main():
    total = 0
    for site, (kind, layouts) in SITES.items():
        truth = {}
        pages = {p: records(kind, p) for p in range(1, PAGES + 1)}
        for layout, render in layouts.items():
            d = ROOT / site / layout
            d.mkdir(parents=True, exist_ok=True)
            for p, r in pages.items():
                (d / f"page-{p}.html").write_text(page_shell(site, p, render(r)), encoding="utf-8")
        for p, r in pages.items():
            truth[f"page-{p}.html"] = r
            total += len(r)
        (ROOT / site / "truth.json").write_text(json.dumps(truth, indent=1, ensure_ascii=True), encoding="utf-8")
    print(f"{len(SITES)} sites, {total} items, {sum(len(v[1]) for v in SITES.values())} layouts")


if __name__ == "__main__":
    main()
