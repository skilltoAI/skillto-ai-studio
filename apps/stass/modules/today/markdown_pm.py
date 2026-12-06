"""Markdown input and validation for the Today ProseMirror document."""
import re
from urllib.parse import urlsplit


INLINE = re.compile(r"(\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|_[^_]+_|`[^`]+`|\[[^\]]+\]\([^\s)]+\))")
LIST = re.compile(r"^(\s*)([-+*]|\d+[.)])\s+(.+)$")
TASK = re.compile(r"^\[([ xX])\]\s+(.+)$")
HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
MEDIA = re.compile(r"/STASS/api/v1/media/[A-Za-z0-9_-]+")
SERIAL = re.compile(r"STA[SP](?:P[A-Z0-9]{6}|R[A-Z0-9]{8})")


def safe_link(value):
    if not isinstance(value, str) or any(ord(char) < 32 for char in value) or "\\" in value:
        raise ValueError("Invalid link")
    if value.startswith("/STASS/") and not urlsplit(value).netloc:
        return value
    parsed = urlsplit(value)
    if parsed.scheme not in ("http", "https", "mailto") or not (parsed.netloc or parsed.scheme == "mailto"):
        raise ValueError("Unsupported link protocol")
    return value


def text_node(text, marks=()):
    node = {"type": "text", "text": text}
    if marks:
        node["marks"] = list(marks)
    return node


def inline(value, marks=()):
    result = []
    for part in INLINE.split(value):
        if not part:
            continue
        if INLINE.fullmatch(part) and part.startswith(("**", "__")):
            result.extend(inline(part[2:-2], (*marks, {"type": "bold"})))
        elif INLINE.fullmatch(part) and part[0] in "*_":
            result.extend(inline(part[1:-1], (*marks, {"type": "italic"})))
        elif INLINE.fullmatch(part) and part.startswith(chr(96)):
            result.append(text_node(part[1:-1], (*marks, {"type": "code"})))
        elif INLINE.fullmatch(part) and part.startswith("["):
            title, href = part[1:-1].split("](", 1)
            result.extend(inline(title, (*marks, {"type": "link", "attrs": {"href": safe_link(href)}})))
        else:
            result.append(text_node(part, marks))
    return result


def paragraph(text=""):
    return {"type": "paragraph", "content": inline(text)} if text else {"type": "paragraph"}


def list_type(match):
    if TASK.match(match[3]):
        return "taskList"
    return "orderedList" if match[2][0].isdigit() else "bulletList"


def read_list(lines, start, first, depth=0):
    if depth > 25:
        raise ValueError("Markdown lists are nested too deeply")
    kind = list_type(first)
    result = {"type": kind, "content": []}
    if kind == "orderedList":
        result["attrs"] = {"start": int(first[2][:-1])}
    indent = len(first[1])
    index = start
    while index < len(lines) and (match := LIST.match(lines[index])) and len(match[1]) == indent and list_type(match) == kind:
        task = TASK.match(match[3])
        item = {"type": "taskItem" if task else "listItem",
                "content": [paragraph(task[2] if task else match[3])]}
        if task:
            item["attrs"] = {"checked": task[1].lower() == "x"}
        index += 1
        while index < len(lines) and (child := LIST.match(lines[index])) and len(child[1]) > indent:
            nested, index = read_list(lines, index, child, depth + 1)
            item["content"].append(nested)
        result["content"].append(item)
    return result, index


def from_markdown(value):
    if not isinstance(value, str) or len(value) > 200_000:
        raise ValueError("contentMarkdown must be text up to 200,000 characters")
    lines = value.splitlines()
    result, pending = [], []

    def flush():
        if pending:
            result.append(paragraph(" ".join(pending)))
            pending.clear()

    fence = chr(96) * 3
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if not line.strip():
            flush()
        elif line.strip().startswith(fence):
            flush()
            language = line.strip()[3:].strip()
            block = []
            while index < len(lines) and not lines[index].strip().startswith(fence):
                block.append(lines[index])
                index += 1
            index += 1
            node = {"type": "codeBlock", "attrs": {"language": language or None}}
            if block and (code := "\n".join(block)):
                node["content"] = [text_node(code)]
            result.append(node)
        elif match := HEADING.match(line):
            flush()
            result.append({"type": "heading", "attrs": {"level": len(match[1])}, "content": inline(match[2])})
        elif match := LIST.match(line):
            flush()
            node, index = read_list(lines, index - 1, match)
            result.append(node)
        else:
            pending.append(line.strip())
    flush()
    return {"type": "doc", "content": result or [paragraph()]}


BLOCKS = {"paragraph", "heading", "codeBlock", "blockquote", "bulletList", "orderedList", "taskList",
          "horizontalRule", "image", "serialReference", "table", "details"}
INLINE_TYPES = {"text", "hardBreak"}
CHILDREN = {
    "doc": BLOCKS, "paragraph": INLINE_TYPES, "heading": INLINE_TYPES, "codeBlock": {"text"},
    "blockquote": BLOCKS, "bulletList": {"listItem"}, "orderedList": {"listItem"},
    "taskList": {"taskItem"}, "listItem": BLOCKS, "taskItem": BLOCKS,
    "table": {"tableRow"}, "tableRow": {"tableCell", "tableHeader"},
    "tableCell": BLOCKS, "tableHeader": BLOCKS,
    "details": {"detailsSummary", "detailsContent"}, "detailsSummary": {"text"}, "detailsContent": BLOCKS,
}
MARKS = {"bold", "italic", "strike", "underline", "code", "link"}
REQUIRED_CONTENT = {"doc", "blockquote", "bulletList", "orderedList", "taskList",
                    "table", "tableCell", "tableHeader", "detailsContent"}


def table_cell_attrs(attrs):
    colspan, rowspan = attrs.get("colspan", 1), attrs.get("rowspan", 1)
    colwidth = attrs.get("colwidth")
    if any(type(span) is not int or not 1 <= span <= 1000 for span in (colspan, rowspan)):
        raise ValueError("Invalid table span")
    if colwidth is not None and (not isinstance(colwidth, list) or len(colwidth) != colspan or
                                 any(type(width) is not int or not 0 <= width <= 100_000 for width in colwidth)):
        raise ValueError("Invalid table column width")
    return {"colspan": colspan, "rowspan": rowspan, "colwidth": colwidth}


def validate_document(document):
    """Normalize to a supported editor schema and project plain text."""
    budget = 200_000

    def node(value, allowed, depth):
        nonlocal budget
        if depth > 30 or not isinstance(value, dict) or value.get("type") not in allowed:
            raise ValueError("Unsupported rich-text document node")
        kind = value["type"]
        budget -= 1
        attrs = value.get("attrs", {})
        children = value.get("content", [])
        if not isinstance(attrs, dict) or not isinstance(children, list):
            raise ValueError("Invalid rich-text node")
        normalized = {"type": kind}
        projected = []
        if kind == "text":
            part = value.get("text")
            if not isinstance(part, str) or not part or children:
                raise ValueError("Invalid text node")
            budget -= len(part)
            keep_marks = []
            for mark in value.get("marks", []):
                if not isinstance(mark, dict) or mark.get("type") not in MARKS:
                    raise ValueError("Unsupported rich-text mark")
                clean = {"type": mark["type"]}
                if mark["type"] == "link":
                    clean["attrs"] = {"href": safe_link(mark.get("attrs", {}).get("href"))}
                keep_marks.append(clean)
            normalized["text"] = part
            if keep_marks:
                normalized["marks"] = keep_marks
            projected.append(part)
        elif children:
            pairs = [node(child, CHILDREN.get(kind, set()), depth + 1) for child in children]
            normalized["content"] = [child for child, _ in pairs]
            separator = "" if kind in ("paragraph", "heading", "codeBlock", "detailsSummary") else "\n"
            if kind == "tableRow":
                separator = "\t"
            projected.append(separator.join(text for _, text in pairs))
        if kind in {"listItem", "taskItem"} and (not children or children[0]["type"] != "paragraph"):
            raise ValueError("List item requires an initial paragraph")
        if kind in REQUIRED_CONTENT and not children:
            raise ValueError("Empty rich-text container")
        if kind == "details":
            if [child["type"] for child in children] != ["detailsSummary", "detailsContent"]:
                raise ValueError("Invalid details block")
            normalized["attrs"] = {"open": attrs.get("open") is True}
        if kind in {"tableCell", "tableHeader"}:
            normalized["attrs"] = table_cell_attrs(attrs)
        if kind == "heading":
            level = attrs.get("level")
            if type(level) is not int or not 1 <= level <= 6:
                raise ValueError("Invalid heading level")
            normalized["attrs"] = {"level": level}
        if kind == "orderedList":
            start = attrs.get("start", 1)
            if type(start) is not int or not 1 <= start <= 1_000_000:
                raise ValueError("Invalid list start")
            normalized["attrs"] = {"start": start}
        if kind == "taskItem":
            normalized["attrs"] = {"checked": attrs.get("checked") is True}
        if kind == "codeBlock":
            language = attrs.get("language")
            if language is not None and (not isinstance(language, str) or len(language) > 60):
                raise ValueError("Invalid code block language")
            normalized["attrs"] = {"language": language}
        if kind == "image":
            src, alt = attrs.get("src"), attrs.get("alt") or ""
            if not isinstance(src, str) or not MEDIA.fullmatch(src) or not isinstance(alt, str) or len(alt) > 500:
                raise ValueError("Images must use uploaded STASS media")
            normalized["attrs"] = {"src": src, "alt": alt}
            projected.append(alt)
        if kind == "serialReference":
            serial = attrs.get("serial")
            if not isinstance(serial, str) or not SERIAL.fullmatch(serial):
                raise ValueError("Invalid STASS reference")
            normalized["attrs"] = {"serial": serial}
            projected.append(serial)
        if kind == "hardBreak":
            projected.append("\n")
        if budget < 0:
            raise ValueError("Rich-text document too large")
        return normalized, "".join(projected)

    return node(document, {"doc"}, 0)
