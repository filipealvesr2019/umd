"""Export UI-Markdown (.umd) documents to clean, standard Markdown (.md).

Converts all UMD visual components ([COLUMNS], [CARD], [PIPELINE], [CHART],
[TABLE], [PROGRESS], [CALLOUT], [TASKS], [IMAGE]) and inline style spans into
portable GitHub-Flavored Markdown while preserving fenced code blocks and
standard Markdown syntax verbatim.
"""
from __future__ import annotations

import re
from pathlib import Path

_FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
_OPEN_TAG_RE = re.compile(
    r"^[ \t]*\[([A-Za-z][A-Za-z0-9_-]*)((?:\s+[^\]]*)?)\s*(/?)\][ \t]*$"
)
_ATTR_RE = re.compile(
    r'([A-Za-z_][A-Za-z0-9_-]*)(?:\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\']+)))?'
)
_NUM_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
_ALIGN_CELL_RE = re.compile(r"^:?-{3,}:?$")
_SPAN_RE = re.compile(r"<span\b[^>]*>(.*?)</span>", re.IGNORECASE | re.DOTALL)
_TASK_LINE_RE = re.compile(r"^\s*[-*+]\s+\[[ xX]\]")

_KNOWN_COMPONENTS = {
    "COLUMNS",
    "CARD",
    "PIPELINE",
    "CHART",
    "TABLE",
    "PROGRESS",
    "CALLOUT",
    "TASKS",
    "IMAGE",
}
_SELF_CLOSING_COMPONENTS = {"PROGRESS", "IMAGE"}


def _parse_attrs(attr_str: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    if not attr_str:
        return attrs
    for match in _ATTR_RE.finditer(attr_str):
        key = match.group(1).lower()
        val = (
            match.group(2)
            if match.group(2) is not None
            else match.group(3)
            if match.group(3) is not None
            else match.group(4)
            if match.group(4) is not None
            else "true"
        )
        attrs[key] = val
    return attrs


def _strip_inline_spans(text: str) -> str:
    """Strip <span style=...> wrappers while preserving inline code spans."""
    parts = re.split(r"(`+[^`]*`+)", text)
    for idx in range(0, len(parts), 2):
        segment = parts[idx]
        while True:
            updated = _SPAN_RE.sub(r"\1", segment)
            if updated == segment:
                break
            segment = updated
        parts[idx] = segment
    return "".join(parts)


def _escape_table_cell(cell: str) -> str:
    cleaned = _strip_inline_spans(cell.strip())
    return re.sub(r"(?<!\\)\|", r"\\|", cleaned)


def _split_pipe_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    buf: list[str] = []
    i = 0
    while i < len(stripped):
        ch = stripped[i]
        if ch == "\\" and i + 1 < len(stripped) and stripped[i + 1] == "|":
            buf.append(r"\|")
            i += 2
            continue
        if ch == "|":
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def _format_blockquote(header: str, body: str) -> str:
    lines: list[str] = []
    if header:
        lines.append(f"> **{header}**")
    body_text = _strip_inline_spans(body.strip())
    if body_text:
        if header:
            lines.append(">")
        for line in body_text.splitlines():
            stripped = line.rstrip()
            lines.append(f"> {stripped}" if stripped else ">")
    return "\n".join(lines)


def _render_table(attrs: dict[str, str], body: str) -> str:
    title = attrs.get("title", "").strip()
    raw_lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if not raw_lines:
        return f"**{title}**" if title else ""
    rows = [_split_pipe_row(ln) for ln in raw_lines]
    headers = [_strip_inline_spans(c) for c in rows[0]]
    col_count = len(headers)

    out: list[str] = []
    if title:
        out.append(f"**{title}**")
        out.append("")

    out.append("| " + " | ".join(headers) + " |")

    data_start = 1
    if len(rows) > 1 and all(_ALIGN_CELL_RE.match(c.strip()) for c in rows[1] if c.strip()):
        align = rows[1][:col_count] + ["---"] * max(0, col_count - len(rows[1]))
        out.append("| " + " | ".join(align) + " |")
        data_start = 2
    else:
        out.append("| " + " | ".join(["---"] * col_count) + " |")

    for row in rows[data_start:]:
        padded = [_strip_inline_spans(c) for c in row[:col_count]] + [""] * max(0, col_count - len(row))
        out.append("| " + " | ".join(padded) + " |")

    return "\n".join(out)


def _render_chart(attrs: dict[str, str], body: str) -> str:
    title = attrs.get("title", "").strip()
    raw_lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if not raw_lines:
        return f"**{title}**" if title else ""
    series_names: list[str] | None = None
    data_lines: list[list[str]] = []

    idx = 0
    if raw_lines[0].upper().startswith("SERIES:"):
        series_part = raw_lines[0].split(":", 1)[1].strip()
        series_names = [s.strip() for s in series_part.split("|") if s.strip()]
        idx = 1

    for ln in raw_lines[idx:]:
        parts = _split_pipe_row(ln)
        if parts:
            data_lines.append(parts)

    if not data_lines:
        return f"**{title}**" if title else ""

    if series_names:
        headers = ["Category"] + series_names
        rows = data_lines
    elif (
        len(data_lines) > 1
        and len(data_lines[0]) >= 3
        and all(not _NUM_RE.match(v.rstrip("%").strip()) for v in data_lines[0][1:])
    ):
        headers = data_lines[0]
        rows = data_lines[1:]
    else:
        max_cols = max(len(r) for r in data_lines)
        if max_cols <= 2:
            headers = ["Item", "Value"]
        else:
            headers = ["Category"] + [f"Series {i}" for i in range(1, max_cols)]
        rows = data_lines

    col_count = len(headers)
    align = ["---"] + ["---:"] * (col_count - 1)

    out: list[str] = []
    if title:
        out.append(f"**{title}**")
        out.append("")
    out.append("| " + " | ".join(_escape_table_cell(h) for h in headers) + " |")
    out.append("| " + " | ".join(align) + " |")
    for row in rows:
        padded = [_escape_table_cell(c) for c in row[:col_count]] + [""] * max(0, col_count - len(row))
        out.append("| " + " | ".join(padded) + " |")
    return "\n".join(out)


def _render_pipeline(attrs: dict[str, str], body: str) -> str:
    raw_lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    if not raw_lines:
        return ""
    out: list[str] = []
    title = attrs.get("title", "").strip()
    if title:
        out.append(f"**{title}**")
        out.append("")
    for line in raw_lines:
        steps = [s.strip() for s in re.split(r"\s*(?:->|→)\s*", line) if s.strip()]
        if steps:
            out.append(" → ".join(f"`{_strip_inline_spans(step)}`" for step in steps))
    return "\n".join(out)


def _render_progress(attrs: dict[str, str]) -> str:
    label = attrs.get("label", "").strip()
    raw_val = attrs.get("value", "0").strip()
    raw_max = attrs.get("max", "100").strip()
    try:
        val_num = float(raw_val)
        max_num = float(raw_max)
        pct = (val_num / max_num * 100.0) if max_num > 0 else 0.0
        pct = max(0.0, min(100.0, pct))
        pct_str = f"{int(round(pct))}%" if abs(pct - round(pct)) < 1e-6 else f"{pct:.1f}%"
    except ValueError:
        pct_str = ""

    prefix = f"**{label}:** " if label else ""
    if pct_str:
        return f"{prefix}{raw_val}/{raw_max} ({pct_str})"
    return f"{prefix}{raw_val}/{raw_max}"


def _render_image(attrs: dict[str, str]) -> str:
    src = attrs.get("src", "").strip()
    alt = attrs.get("alt", "").strip()
    caption = attrs.get("caption", "").strip()
    if not src:
        return ""
    md = f"![{alt}]({src})"
    if caption:
        md += f"\n\n*{caption}*"
    return md


def _render_callout(attrs: dict[str, str], body: str) -> str:
    title = attrs.get("title", "").strip()
    tone = attrs.get("tone", "note").strip()
    header = title or tone.capitalize()
    return _format_blockquote(header, _convert_lines(body.splitlines()))


def _render_card(attrs: dict[str, str], body: str) -> str:
    title = attrs.get("title", "").strip()
    return _format_blockquote(title, _convert_lines(body.splitlines()))


def _render_tasks(attrs: dict[str, str], body: str) -> str:
    raw_lines = [ln.rstrip() for ln in body.splitlines() if ln.strip()]
    if not raw_lines:
        return ""
    out: list[str] = []
    title = attrs.get("title", "").strip()
    if title:
        out.append(f"**{title}**")
        out.append("")
    for line in raw_lines:
        cleaned = _strip_inline_spans(line.strip())
        if _TASK_LINE_RE.match(cleaned):
            out.append(cleaned)
        else:
            out.append(f"- [ ] {cleaned}")
    return "\n".join(out)


def _extract_cards_only(body: str) -> list[tuple[dict[str, str], str]] | None:
    """If body consists solely of [CARD]...[/CARD] blocks, return them; else None."""
    lines = body.splitlines()
    cards: list[tuple[dict[str, str], str]] = []
    i = 0
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        m = _OPEN_TAG_RE.match(lines[i])
        if not m or m.group(1).upper() != "CARD" or m.group(3) == "/":
            return None
        attrs = _parse_attrs(m.group(2))
        close_idx = _find_matching_close(lines, i + 1, "CARD")
        if close_idx == -1:
            return None
        card_body = "\n".join(lines[i + 1 : close_idx])
        cards.append((attrs, card_body))
        i = close_idx + 1
    return cards if cards else None


def _render_columns(body: str) -> str:
    cards = _extract_cards_only(body)
    if cards:
        converted_cards = [
            (attrs, _convert_lines(card_body.splitlines())) for attrs, card_body in cards
        ]
        non_empty = [
            [ln.strip() for ln in converted.splitlines() if ln.strip()]
            for _, converted in converted_cards
        ]
        if all(len(lines) <= 1 for lines in non_empty):
            headers = [_escape_table_cell(attrs.get("title", "") or "Metric") for attrs, _ in cards]
            values = [" — ".join(_escape_table_cell(ln) for ln in lines) for lines in non_empty]
            return "\n".join(
                [
                    "| " + " | ".join(headers) + " |",
                    "| " + " | ".join(["---"] * len(headers)) + " |",
                    "| " + " | ".join(values) + " |",
                ]
            )
        blocks: list[str] = []
        for (attrs, converted) in converted_cards:
            title = attrs.get("title", "").strip()
            content = converted.strip()
            if title and content:
                blocks.append(f"**{title}**\n\n{content}")
            elif title or content:
                blocks.append(title or content)
        return "\n\n".join(blocks)
    return _convert_lines(body.splitlines())


def _find_matching_close(lines: list[str], start_idx: int, tag_name: str) -> int:
    depth = 1
    close_re = re.compile(rf"^[ \t]*\[/{re.escape(tag_name)}\][ \t]*$", re.IGNORECASE)
    in_fence = False
    fence_char = ""
    fence_len = 0

    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and not line.strip()[len(marker) :].strip():
                in_fence = False
            continue
        if in_fence:
            continue

        if close_re.match(line):
            depth -= 1
            if depth == 0:
                return idx
            continue

        open_match = _OPEN_TAG_RE.match(line)
        if open_match and open_match.group(1).upper() == tag_name and open_match.group(3) != "/":
            depth += 1

    return -1


def _convert_lines(lines: list[str]) -> str:
    output: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    i = 0

    while i < len(lines):
        line = lines[i]
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and not line.strip()[len(marker) :].strip():
                in_fence = False
            output.append(line)
            i += 1
            continue

        if in_fence:
            output.append(line)
            i += 1
            continue

        open_match = _OPEN_TAG_RE.match(line)
        if open_match:
            tag = open_match.group(1).upper()
            if tag in _KNOWN_COMPONENTS:
                attrs = _parse_attrs(open_match.group(2))
                is_self_closing = open_match.group(3) == "/" or tag in _SELF_CLOSING_COMPONENTS

                if is_self_closing:
                    if tag == "PROGRESS":
                        rendered = _render_progress(attrs)
                    elif tag == "IMAGE":
                        rendered = _render_image(attrs)
                    else:
                        rendered = ""
                    if rendered:
                        output.append(rendered)
                    i += 1
                    continue

                close_idx = _find_matching_close(lines, i + 1, tag)
                if close_idx != -1:
                    body = "\n".join(lines[i + 1 : close_idx])
                    if tag == "COLUMNS":
                        rendered = _render_columns(body)
                    elif tag == "CARD":
                        rendered = _render_card(attrs, body)
                    elif tag == "PIPELINE":
                        rendered = _render_pipeline(attrs, body)
                    elif tag == "CHART":
                        rendered = _render_chart(attrs, body)
                    elif tag == "TABLE":
                        rendered = _render_table(attrs, body)
                    elif tag == "CALLOUT":
                        rendered = _render_callout(attrs, body)
                    elif tag == "TASKS":
                        rendered = _render_tasks(attrs, body)
                    else:
                        rendered = _convert_lines(lines[i + 1 : close_idx])
                    if rendered:
                        output.append(rendered)
                    i = close_idx + 1
                    continue

        output.append(_strip_inline_spans(line))
        i += 1

    return _normalize_blank_lines(output)


def _normalize_blank_lines(lines: list[str]) -> str:
    """Collapse runs of multiple blank lines outside fenced code blocks."""
    cleaned: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0
    blank_run = 0

    for chunk in lines:
        for line in chunk.split("\n"):
            fence_match = _FENCE_RE.match(line)
            if fence_match:
                marker = fence_match.group(1)
                if not in_fence:
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                elif marker[0] == fence_char and len(marker) >= fence_len and not line.strip()[len(marker) :].strip():
                    in_fence = False
                blank_run = 0
                cleaned.append(line)
                continue

            if in_fence:
                cleaned.append(line)
                continue

            if not line.strip():
                blank_run += 1
                if blank_run <= 1 and cleaned:
                    cleaned.append("")
            else:
                blank_run = 0
                cleaned.append(line)

    while cleaned and not cleaned[-1].strip():
        cleaned.pop()

    if not cleaned:
        return ""
    return "\n".join(cleaned) + "\n"


def export_to_markdown(source: str) -> str:
    """Convert a UMD document string into clean standard Markdown."""
    normalized = source.replace("\r\n", "\n").replace("\r", "\n")
    return _convert_lines(normalized.split("\n"))


def export_file_to_markdown(
    source_path: str | Path,
    output_path: str | Path | None = None,
) -> Path:
    """Export a `.umd` file to `.md` (defaults to the same folder and stem)."""
    src = Path(source_path)
    dst = Path(output_path) if output_path is not None else src.with_suffix(".md")
    markdown = export_to_markdown(src.read_text(encoding="utf-8"))
    dst.write_text(markdown, encoding="utf-8")
    return dst


def export_to_umd(source: str) -> str:
    """Return the UMD text for a Markdown document.

    UMD is a Markdown superset, so every standard Markdown element (headings,
    lists, quotes, tables, code, links, images and inline styles) is already
    valid UMD. The conversion normalizes line endings and keeps the content.
    """
    return source.replace("\r\n", "\n").replace("\r", "\n")


def export_file_to_umd(
    source_path: str | Path,
    output_path: str | Path | None = None,
) -> Path:
    """Export a `.md` file to `.umd` (defaults to the same folder and stem)."""
    src = Path(source_path)
    dst = Path(output_path) if output_path is not None else src.with_suffix(".umd")
    umd = export_to_umd(src.read_text(encoding="utf-8"))
    dst.write_text(umd, encoding="utf-8")
    return dst
