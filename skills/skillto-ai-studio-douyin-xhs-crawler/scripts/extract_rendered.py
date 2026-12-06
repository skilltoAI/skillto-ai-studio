"""Extract allowlisted fields from a bounded HTML fragment captured in Studio."""
import argparse
import json
from pathlib import Path
from urllib.parse import urljoin, urlsplit


def field_spec(value):
    name, equals, selector = value.partition("=")
    if not equals or not name.isidentifier() or not selector:
        raise argparse.ArgumentTypeError("use NAME=CSS or NAME=CSS@href")
    if selector.endswith("@href"):
        return name, selector[:-5], "href"
    return name, selector, None


def extract(html, page_url, row_selector, fields, limit):
    from scrapling import Selector

    document = Selector(html)
    rows = []
    for item in document.css(row_selector)[:limit]:
        row = {}
        for name, selector, attribute in fields:
            element = item.css(selector).first
            if element is None:
                row[name] = None
                continue
            if attribute == "href":
                href = element.attrib.get("href", "").strip()
                target = urljoin(page_url, href) if href else ""
                url = urlsplit(target)
                row[name] = target if url.scheme in ("https", "http") and url.hostname and not url.username else None
            else:
                row[name] = element.get_all_text(strip=True) or None
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--page-url", required=True)
    parser.add_argument("--rows", required=True)
    parser.add_argument("--field", type=field_spec, action="append", required=True)
    parser.add_argument("--limit", type=int, default=30)
    args = parser.parse_args()
    page = urlsplit(args.page_url)
    if page.scheme not in ("https", "http") or not page.hostname or page.username:
        parser.error("--page-url must be an HTTP(S) page URL without credentials")
    if not 1 <= args.limit <= 500:
        parser.error("--limit must be between 1 and 500")
    if len({name for name, _, _ in args.field}) != len(args.field):
        parser.error("field names must be unique")
    with args.input.open("rb") as source:
        content = source.read(2_000_001)
    if len(content) > 2_000_000:
        parser.error("capture a smaller result fragment")
    print(json.dumps(extract(content.decode("utf-8-sig"), args.page_url, args.rows, args.field, args.limit)))


if __name__ == "__main__":
    main()
