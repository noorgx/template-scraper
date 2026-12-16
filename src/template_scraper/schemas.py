"""Target schemas: what the customer wants from each site. The model maps page markup onto these."""

from .template import TargetField, TargetSchema

F = TargetField

SCHEMAS: dict[str, TargetSchema] = {
    "books": TargetSchema(
        name="book listing",
        fields=[
            F(
                name="title",
                type="string",
                description="full book title (not truncated)",
            ),
            F(
                name="author",
                type="string",
                description="author name only, without 'by'",
            ),
            F(
                name="price",
                type="number",
                description="price as a number, no currency",
            ),
            F(name="rating", type="integer", description="star rating 1 to 5"),
            F(
                name="in_stock",
                type="boolean",
                description="true when the book is available",
            ),
            F(name="url", type="url", description="link to the book page"),
        ],
    ),
    "jobs": TargetSchema(
        name="job listing",
        fields=[
            F(name="title", type="string", description="job title"),
            F(name="company", type="string", description="hiring company"),
            F(name="location", type="string", description="city"),
            F(
                name="salary_min",
                type="integer",
                description="lower end of the yearly salary in USD, full number e.g. 120000",
                min=10_000,
            ),
            F(
                name="salary_max",
                type="integer",
                description="upper end of the yearly salary in USD, full number",
                min=10_000,
            ),
            F(name="posted", type="date", description="date posted, ISO YYYY-MM-DD"),
            F(name="url", type="url", description="link to the job page"),
        ],
        rules=["salary_min <= salary_max"],
    ),
    "realty": TargetSchema(
        name="home listing",
        fields=[
            F(name="address", type="string", description="street address with city"),
            F(name="price", type="integer", description="asking price in USD"),
            F(name="beds", type="integer", description="bedrooms"),
            F(name="baths", type="integer", description="bathrooms"),
            F(name="sqft", type="integer", description="floor area in square feet"),
            F(name="url", type="url", description="link to the listing"),
        ],
    ),
    "gadgets": TargetSchema(
        name="product listing",
        fields=[
            F(name="name", type="string", description="product name"),
            F(
                name="price",
                type="number",
                description="regular price (the higher, crossed-out price when on sale)",
            ),
            F(
                name="sale_price",
                type="number",
                description="discounted price, only when on sale",
                required=False,
            ),
            F(name="sku", type="string", description="product code"),
            F(name="stock", type="integer", description="units in stock"),
            F(name="url", type="url", description="link to the product page"),
        ],
        rules=["sale_price < price"],
    ),
    "events": TargetSchema(
        name="event listing",
        fields=[
            F(name="name", type="string", description="event name"),
            F(name="date", type="date", description="event date, ISO YYYY-MM-DD"),
            F(name="venue", type="string", description="venue name only"),
            F(name="city", type="string", description="city only"),
            F(
                name="price",
                type="number",
                description="lowest ticket price, number only",
            ),
            F(name="url", type="url", description="link to the event page"),
        ],
    ),
    "recipes": TargetSchema(
        name="recipe listing",
        fields=[
            F(name="title", type="string", description="recipe title"),
            F(name="author", type="string", description="author name only"),
            F(name="minutes", type="integer", description="total time in minutes"),
            F(name="rating", type="number", description="average rating, e.g. 4.5"),
            F(name="reviews", type="integer", description="number of reviews"),
            F(name="url", type="url", description="link to the recipe"),
        ],
    ),
}

SITE_KIND = {
    "bookshelf": "books",
    "hireboard": "jobs",
    "homefinder": "realty",
    "voltmart": "gadgets",
    "gigguide": "events",
    "pantry": "recipes",
}
