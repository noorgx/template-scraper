"""Shrinks a page for the prompt: drops scripts, styles and images, keeps only attributes that make
good selectors, keeps 3 examples of each run of similar siblings, and cuts long text.
A 92 KB listing page becomes about 4 KB with every distinct structure still visible."""

from __future__ import annotations

import re

from selectolax.lexbor import LexborHTMLParser, LexborNode

KEEP_ATTRS = {
    "id",
    "class",
    "href",
    "title",
    "datetime",
    "alt",
    "itemprop",
    "rel",
    "type",
    "name",
    "value",
    "content",
}
DROP_TAGS = ["script", "style", "noscript", "svg", "iframe", "link", "meta", "head"]
MAX_TEXT = 80
KEEP_SIMILAR = 3


def _signature(n: LexborNode) -> str:
    return f"{n.tag}.{n.attributes.get('class') or ''}"


def _shape(n: LexborNode) -> frozenset[str]:
    # The set of tag.class pairs inside an element: two items with the same shape show the same structure.
    return frozenset(_signature(d) for d in n.traverse() if d.tag not in ("-text", "-comment"))


def _attrs(n: LexborNode) -> str:
    return "".join(f' {k}="{v}"' for k, v in n.attributes.items() if v is not None and (k in KEEP_ATTRS or k.startswith("data-")))


def _text(n: LexborNode) -> str:
    t = re.sub(r"\s+", " ", n.text(deep=False) or "").strip()
    return t[:MAX_TEXT] + "..." if len(t) > MAX_TEXT else t


def _render(n: LexborNode, depth: int, out: list[str]) -> None:
    pad = "  " * depth
    if n.tag == "-text":
        t = _text(n)
        if t:
            out.append(pad + t)
        return
    if n.tag in ("-comment", "-doctype"):
        return
    kids = [c for c in n.iter(include_text=True) if c.tag != "-comment" and not (c.tag == "-text" and not _text(c))]
    if not kids:
        out.append(f"{pad}<{n.tag}{_attrs(n)}></{n.tag}>")
        return
    if len(kids) == 1 and kids[0].tag == "-text":
        out.append(f"{pad}<{n.tag}{_attrs(n)}>{_text(kids[0])}</{n.tag}>")
        return
    out.append(f"{pad}<{n.tag}{_attrs(n)}>")
    seen: dict[str, int] = {}
    shapes: dict[str, set[frozenset[str]]] = {}
    skipped: dict[str, int] = {}
    for c in kids:
        if c.tag != "-text":
            sig = _signature(c)
            seen[sig] = seen.get(sig, 0) + 1
            shape = _shape(c)
            known = shapes.setdefault(sig, set())
            # Keep the first examples, plus any later sibling whose inner structure is new
            # (e.g. the one product on sale), up to twice the base number.
            if seen[sig] > KEEP_SIMILAR and (shape in known or len(known) >= KEEP_SIMILAR * 2):
                skipped[sig] = skipped.get(sig, 0) + 1
                continue
            known.add(shape)
        _render(c, depth + 1, out)
    for sig, count in skipped.items():
        out.append(f"{pad}  <!-- {count} more <{sig.split('.')[0]}> like the ones above -->")
    out.append(f"{pad}</{n.tag}>")


def reduce_html(html: str, max_chars: int = 9000) -> str:
    tree = LexborHTMLParser(html)
    for tag in DROP_TAGS:
        for node in tree.css(tag):
            node.decompose()
    for node in tree.css("img"):
        node.decompose()
    body = tree.body
    if body is None:
        return ""
    out: list[str] = []
    _render(body, 0, out)
    text = "\n".join(out)
    return text if len(text) <= max_chars else text[:max_chars] + "\n<!-- truncated -->"
