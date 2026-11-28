"""Vendor catalogue: each offer is a PAIR of design templates (SVG). Only names/descriptions are public."""


def _svg(title, bg, fg, shape):
    shapes = {
        "circle": f'<circle cx="200" cy="130" r="60" fill="{fg}"/>',
        "square": f'<rect x="140" y="70" width="120" height="120" fill="{fg}"/>',
        "triangle": f'<polygon points="200,60 270,190 130,190" fill="{fg}"/>',
        "bars": "".join(
            f'<rect x="{120 + i * 40}" y="{190 - h}" width="28" height="{h}" fill="{fg}"/>'
            for i, h in enumerate([50, 90, 130, 80])
        ),
    }
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 260">'
        f'<rect width="400" height="260" fill="{bg}"/>{shapes[shape]}'
        f'<text x="200" y="235" font-family="sans-serif" font-size="20" '
        f'text-anchor="middle" fill="{fg}">{title}</text></svg>'
    )


def _item(name, desc, filename, svg):
    return {"name": name, "desc": desc, "filename": filename, "content": svg.encode()}


CATALOG = [
    {
        "id": "logos",
        "title": "Logo templates",
        "items": [
            _item("Minimal Logo", "Clean circle mark, light theme", "minimal-logo.svg",
                  _svg("Minimal Logo", "#f8f9fa", "#0d6efd", "circle")),
            _item("Bold Logo", "Heavy square mark, dark theme", "bold-logo.svg",
                  _svg("Bold Logo", "#212529", "#ffc107", "square")),
        ],
    },
    {
        "id": "posters",
        "title": "Poster templates",
        "items": [
            _item("Event Poster", "Triangle motif for events", "event-poster.svg",
                  _svg("Event Poster", "#198754", "#ffffff", "triangle")),
            _item("Report Poster", "Bar-chart style for reports", "report-poster.svg",
                  _svg("Report Poster", "#fff3cd", "#842029", "bars")),
        ],
    },
    {
        "id": "cards",
        "title": "Business card templates",
        "items": [
            _item("Classic Card", "Square emblem, navy theme", "classic-card.svg",
                  _svg("Classic Card", "#0a2540", "#ffffff", "square")),
            _item("Modern Card", "Circle emblem, pink theme", "modern-card.svg",
                  _svg("Modern Card", "#fde2e4", "#d63384", "circle")),
        ],
    },
]


def public_catalog():
    """What every visitor may see: no template content."""
    return [
        {"id": o["id"], "title": o["title"],
         "items": [{k: i[k] for k in ("name", "desc", "filename")} for i in o["items"]]}
        for o in CATALOG
    ]


def get_offer(offer_id):
    return next((o for o in CATALOG if o["id"] == offer_id), None)
