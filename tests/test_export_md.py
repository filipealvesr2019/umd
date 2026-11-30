"""Tests for the "Export .md" / "Export .umd" menu options and both exporters.

Covers every visual component, the plain-Markdown elements that must survive the
conversion, nested components, the VS Code menu wiring and the JS extension port
in both directions (.umd -> .md and .md -> .umd).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from umd import cli
from umd.exporter import (
    export_file_to_markdown,
    export_file_to_umd,
    export_to_markdown,
    export_to_umd,
)
from umd.installer import PACKAGE_JSON

ROOT = Path(__file__).resolve().parent.parent
EDITOR_HTML = ROOT / "editor.html"
EXTENSION_TEMPLATE = ROOT / "extension_template.js"
EXTENSION_JS = ROOT / "vs_code_extension" / "extension.js"
SHIPPED_PACKAGE_JSON = ROOT / "vs_code_extension" / "package.json"
EXAMPLES = ROOT / "examples"

TEXT_UMD = """# Heading 1

## Heading 2

### Heading 3

#### Heading 4

##### Heading 5

###### Heading 6

Paragraph with **bold**, *italic*, _also italic_, ~~strike~~, `inline code` and [link](https://example.com).

> A quote
> second line

---

- bullet one
- bullet two

1. first
2. second

- [ ] pending
- [x] done

```python
def hello():
    return "world"
```
"""

VISUAL_UMD = """[COLUMNS]
[CARD title="Receita"]
R$ 10.000
[/CARD]
[CARD title="Custo"]
R$ 4.000
[/CARD]
[/COLUMNS]

[CARD title="Resumo"]
Texto do card.
[/CARD]

[PIPELINE title="Fluxo"]
Ingestão -> Modelo → Relatório
[/PIPELINE]

[CHART title="Crescimento"]
SERIES: Receita | Custo
Jan | 10 | 4
Fev | 12 | 5
[/CHART]

[TABLE title="Vendas"]
Item | Quantidade
Café | 2
[/TABLE]

[PROGRESS label="Meta" value="3" max="4"/]

[CALLOUT title="Atenção" tone="warning"]
Confira os números.
[/CALLOUT]

[TASKS title="Pendências"]
- [x] Fechar o mês
[/TASKS]

[IMAGE src="./logo.png" alt="Logo" caption="Marca"/]
"""

NESTED_UMD = """[CARD title="Resumo"]
[TABLE]
A | B
1 | 2
[/TABLE]
[/CARD]

[CALLOUT title="Nota"]
[CARD title="Interno"]
valor
[/CARD]
[/CALLOUT]

[COLUMNS]
[CARD title="Receita"]
[CHART]
SERIES: X
a | 1
[/CHART]
[/CARD]
[/COLUMNS]
"""

FULL_UMD = TEXT_UMD + "\n" + VISUAL_UMD + "\n" + NESTED_UMD

COMPONENT_TAGS = (
    "[COLUMNS",
    "[CARD",
    "[PIPELINE",
    "[CHART",
    "[TABLE",
    "[PROGRESS",
    "[CALLOUT",
    "[TASKS",
    "[IMAGE",
)


@pytest.fixture
def folder():
    with tempfile.TemporaryDirectory() as directory:
        yield Path(directory)


def _assert_no_component_tags(markdown):
    for tag in COMPONENT_TAGS:
        assert tag not in markdown, f"leftover {tag} in exported Markdown"


def test_visual_components_are_all_converted():
    markdown = export_to_markdown(VISUAL_UMD)

    # COLUMNS + CARD
    assert "| Receita | Custo |" in markdown
    assert "| R$ 10.000 | R$ 4.000 |" in markdown

    # CARD
    assert "> **Resumo**" in markdown
    assert "> Texto do card." in markdown

    # PIPELINE
    assert "**Fluxo**" in markdown
    assert "`Ingestão` → `Modelo` → `Relatório`" in markdown

    # CHART
    assert "**Crescimento**" in markdown
    assert "| Category | Receita | Custo |" in markdown
    assert "| --- | ---: | ---: |" in markdown
    assert "| Jan | 10 | 4 |" in markdown
    assert "| Fev | 12 | 5 |" in markdown

    # TABLE
    assert "**Vendas**" in markdown
    assert "| Item | Quantidade |" in markdown
    assert "| Café | 2 |" in markdown

    # PROGRESS
    assert "**Meta:** 3/4 (75%)" in markdown

    # CALLOUT
    assert "> **Atenção**" in markdown
    assert "> Confira os números." in markdown

    # TASKS
    assert "**Pendências**" in markdown
    assert "- [x] Fechar o mês" in markdown

    # IMAGE
    assert "![Logo](./logo.png)" in markdown
    assert "*Marca*" in markdown

    _assert_no_component_tags(markdown)


def test_textual_elements_survive_the_conversion():
    markdown = export_to_markdown(TEXT_UMD)

    for level in range(1, 7):
        assert f"{'#' * level} Heading {level}" in markdown
    assert "**bold**" in markdown
    assert "*italic*" in markdown
    assert "_also italic_" in markdown
    assert "~~strike~~" in markdown
    assert "`inline code`" in markdown
    assert "[link](https://example.com)" in markdown
    assert "> A quote\n> second line" in markdown
    assert "---" in markdown
    assert "- bullet one" in markdown
    assert "1. first" in markdown
    assert "- [ ] pending" in markdown
    assert "- [x] done" in markdown
    assert '```python\ndef hello():\n    return "world"\n```' in markdown

    assert export_to_markdown(markdown) == markdown


def test_nested_components_are_converted_recursively():
    markdown = export_to_markdown(NESTED_UMD)

    assert "> **Resumo**" in markdown
    assert "> | A | B |" in markdown
    assert "> | 1 | 2 |" in markdown
    assert "Interno" in markdown
    assert "valor" in markdown
    assert "**Receita**" in markdown
    assert "| Category | X |" in markdown
    assert "| a | 1 |" in markdown

    _assert_no_component_tags(markdown)


def test_columns_with_block_content_stay_readable():
    markdown = export_to_markdown(
        "[COLUMNS]\n[CARD title=\"Receita\"]\n[CHART]\nSERIES: X\na | 1\n[/CHART]\n"
        "[/CARD]\n[/COLUMNS]"
    )

    assert "**Receita**\n\n| Category | X |\n| --- | ---: |\n| a | 1 |" in markdown
    assert "\\| Category" not in markdown


def test_table_alignment_and_escaped_pipes():
    markdown = export_to_markdown(
        "[TABLE title=\"Métricas\"]\nMétrica | Valor\n--- | ---:\nLatência | 42\n"
        "[/TABLE]\n\n[TABLE]\nA | B\na \\| b | 2\n[/TABLE]"
    )

    assert "**Métricas**" in markdown
    assert "| Métrica | Valor |" in markdown
    assert "| --- | ---: |" in markdown
    assert "| Latência | 42 |" in markdown
    assert "| a \\| b | 2 |" in markdown


def test_chart_variants():
    two_columns = export_to_markdown(
        "[CHART title=\"Latência\"]\n1k | 18\n8k | 24\n[/CHART]"
    )
    assert "**Latência**" in two_columns
    assert "| Item | Value |" in two_columns
    assert "| --- | ---: |" in two_columns
    assert "| 1k | 18 |" in two_columns

    header_row = export_to_markdown(
        "[CHART]\nModelo | Precisão | Custo\nA | 90 | 10\n[/CHART]"
    )
    assert "| Modelo | Precisão | Custo |" in header_row
    assert "| A | 90 | 10 |" in header_row

    empty = export_to_markdown('[CHART title="Vazio"]\n[/CHART]')
    assert empty.strip() == "**Vazio**"

    empty_table = export_to_markdown('[TABLE title="Vazia"]\n[/TABLE]')
    assert empty_table.strip() == "**Vazia**"


def test_progress_image_and_tasks_edges():
    assert export_to_markdown('[PROGRESS label="Meta" value="3"/]').strip() == (
        "**Meta:** 3/100 (3%)"
    )
    assert export_to_markdown('[PROGRESS label="Meta" value="x" max="4"/]').strip() == (
        "**Meta:** x/4"
    )
    assert export_to_markdown("[IMAGE alt=\"A\"/]").strip() == ""
    assert export_to_markdown("[IMAGE src=\"a.png\" alt=\"A\"/]").strip() == "![A](a.png)"
    assert export_to_markdown("[TASKS title=\"Lista\"]\nFazer algo\n[/TASKS]").strip() == (
        "**Lista**\n\n- [ ] Fazer algo"
    )
    assert export_to_markdown("[CARD]\nConteúdo\n[/CARD]").strip() == "> Conteúdo"
    assert export_to_markdown("[CALLOUT tone=\"warning\"]\nAtenção!\n[/CALLOUT]").strip() == (
        "> **Warning**\n>\n> Atenção!"
    )


def test_inline_styles_are_stripped_but_code_is_untouched():
    markdown = export_to_markdown(
        'Use `<span style="color:red">x</span>` aqui e '
        '<span style="color:red">ali</span>.'
    )

    assert '`<span style="color:red">x</span>`' in markdown
    assert "aqui e ali." in markdown


def test_fenced_code_blocks_are_preserved_verbatim():
    source = "```umd\n[TABLE]\nA | B\n[/TABLE]\n```\n"
    markdown = export_to_markdown(source)

    assert markdown == source


def test_unknown_tags_are_left_as_plain_text():
    markdown = export_to_markdown('[FOO bar="1"]\nconteúdo\n[/FOO]')

    assert '[FOO bar="1"]' in markdown
    assert "[/FOO]" in markdown


def test_crlf_and_standard_markdown_are_supported():
    assert export_to_markdown("# Ok\r\n\r\nTexto\r\n") == "# Ok\n\nTexto\n"
    assert export_to_markdown("# Ok\n\nTexto\n") == "# Ok\n\nTexto\n"


def test_exported_markdown_is_idempotent():
    for source in (TEXT_UMD, VISUAL_UMD, NESTED_UMD, FULL_UMD):
        once = export_to_markdown(source)
        assert export_to_markdown(once) == once


def test_export_to_umd_preserves_every_visual_and_textual_element():
    umd = export_to_umd(FULL_UMD)

    assert umd == FULL_UMD
    for level in range(1, 7):
        assert f"{'#' * level} Heading {level}" in umd
    assert "**bold**" in umd
    assert "`inline code`" in umd
    assert "- [x] done" in umd
    assert "```python" in umd
    for tag in COMPONENT_TAGS:
        assert tag in umd


def test_md_to_umd_to_md_keeps_the_document():
    assert export_to_markdown(export_to_umd(FULL_UMD)) == export_to_markdown(FULL_UMD)
    assert export_to_markdown(export_to_umd(TEXT_UMD)) == export_to_markdown(TEXT_UMD)


def test_export_file_to_umd_writes_beside_the_md(folder):
    source = folder / "notes.md"
    source.write_text(FULL_UMD, encoding="utf-8")

    output = export_file_to_umd(source)

    assert output == folder / "notes.umd"
    assert output.exists()
    assert output.read_text(encoding="utf-8") == FULL_UMD
    assert source.read_text(encoding="utf-8") == FULL_UMD


def test_export_file_to_umd_honours_explicit_output_path(folder):
    source = folder / "notes.markdown"
    source.write_text(TEXT_UMD, encoding="utf-8")
    target = folder / "docs" / "notes-exportado.umd"
    target.parent.mkdir()

    assert export_file_to_umd(source, target) == target
    assert target.read_text(encoding="utf-8") == TEXT_UMD


def test_cli_export_umd_defaults_to_the_md_folder(folder, capsys):
    source = folder / "notes.markdown"
    source.write_text(FULL_UMD, encoding="utf-8")

    assert cli.main(["export-umd", str(source)]) == 0

    output = folder / "notes.umd"
    assert output.exists()
    assert output.read_text(encoding="utf-8") == FULL_UMD
    printed = capsys.readouterr().out
    assert "exportado:" in printed
    assert str(output) in printed


def test_cli_export_umd_honours_output_option(folder):
    source = folder / "notes.md"
    source.write_text(TEXT_UMD, encoding="utf-8")
    target = folder / "custom.umd"

    assert cli.main(["export-umd", str(source), "-o", str(target)]) == 0

    assert target.exists()
    assert not (folder / "notes.umd").exists()


def test_cli_export_umd_reports_missing_files(folder, capsys):
    assert cli.main(["export-umd", str(folder / "missing.md")]) == 2
    assert "erro:" in capsys.readouterr().err


def test_markdown_examples_export_to_umd(folder):
    for example in (ROOT / "README.md", ROOT / "docs" / "TUTORIAL.md", EXAMPLES / "exemplos.md"):
        text = example.read_text(encoding="utf-8")
        source = folder / example.name
        source.write_text(text, encoding="utf-8")

        output = export_file_to_umd(source)

        assert output == source.with_suffix(".umd")
        assert output.read_text(encoding="utf-8") == export_to_umd(text)
        assert export_to_markdown(output.read_text(encoding="utf-8")) == export_to_markdown(text)


def test_export_file_writes_md_beside_the_umd(folder):
    source = folder / "relatorio.umd"
    source.write_text(VISUAL_UMD, encoding="utf-8")

    output = export_file_to_markdown(source)

    assert output == folder / "relatorio.md"
    assert output.exists()
    assert output.read_text(encoding="utf-8") == export_to_markdown(VISUAL_UMD)
    assert source.read_text(encoding="utf-8") == VISUAL_UMD


def test_export_file_honours_explicit_output_path(folder):
    source = folder / "relatorio.umd"
    source.write_text(TEXT_UMD, encoding="utf-8")
    target = folder / "docs" / "relatorio-exportado.md"
    target.parent.mkdir()

    assert export_file_to_markdown(source, target) == target
    assert target.exists()


def test_cli_export_md_defaults_to_the_umd_folder(folder, capsys):
    source = folder / "sales_report.umd"
    source.write_text(VISUAL_UMD, encoding="utf-8")

    assert cli.main(["export-md", str(source)]) == 0

    output = folder / "sales_report.md"
    assert output.exists()
    assert output.read_text(encoding="utf-8") == export_to_markdown(VISUAL_UMD)
    printed = capsys.readouterr().out
    assert "exportado:" in printed
    assert str(output) in printed


def test_cli_export_md_honours_output_option(folder):
    source = folder / "sales_report.umd"
    source.write_text(TEXT_UMD, encoding="utf-8")
    target = folder / "custom.md"

    assert cli.main(["export-md", str(source), "-o", str(target)]) == 0

    assert target.exists()
    assert not (folder / "sales_report.md").exists()


def test_cli_export_md_reports_missing_files(folder, capsys):
    assert cli.main(["export-md", str(folder / "missing.umd")]) == 2
    assert "erro:" in capsys.readouterr().err


def test_every_example_umd_exports_cleanly(folder):
    for example in sorted(EXAMPLES.glob("*.umd")):
        source = folder / example.name
        source.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")

        output = export_file_to_markdown(source)
        markdown = output.read_text(encoding="utf-8")

        assert output == source.with_suffix(".md")
        assert markdown.strip()
        for line in markdown.splitlines():
            for tag in COMPONENT_TAGS:
                assert not line.lstrip().startswith(tag), (
                    f"{example.name} leaked {tag} on line: {line!r}"
                )
        assert export_to_markdown(markdown) == markdown


def _assert_menu_command(contributes, menus_key, command, extension):
    entries = contributes["menus"][menus_key]
    assert any(
        entry["command"] == command and extension in entry.get("when", "")
        for entry in entries
    ), f"Missing {command} for {extension} in {menus_key}"


def _assert_export_menus(contributes, activation_events):
    commands = {c["command"]: c["title"] for c in contributes["commands"]}
    assert commands.get("umd.exportMd") == "Export .md"
    assert commands.get("umd.exportUmd") == "Export .umd"
    assert "onCommand:umd.exportMd" in activation_events
    assert "onCommand:umd.exportUmd" in activation_events

    for menu_key in ("explorer/context", "editor/context", "editor/title/context"):
        _assert_menu_command(contributes, menu_key, "umd.exportMd", ".umd")
        _assert_menu_command(contributes, menu_key, "umd.exportUmd", ".md")


def test_extension_menu_exposes_both_export_commands():
    _assert_export_menus(PACKAGE_JSON["contributes"], PACKAGE_JSON["activationEvents"])


def test_shipped_package_json_declares_both_export_commands():
    shipped = json.loads(SHIPPED_PACKAGE_JSON.read_text(encoding="utf-8"))
    _assert_export_menus(shipped["contributes"], shipped["activationEvents"])


def test_shipped_extension_js_is_synced_with_the_template():
    assert EXTENSION_JS.read_text(encoding="utf-8") == EXTENSION_TEMPLATE.read_text(
        encoding="utf-8"
    ), "run python vs_code_extension/sync.py after editing extension_template.js"


def test_extension_registers_the_export_command():
    source = EXTENSION_TEMPLATE.read_text(encoding="utf-8")

    assert "umd.exportMd" in source
    assert "umd.exportUmd" in source
    assert "exportUmdFile" in source
    assert "exportMarkdownFile" in source
    assert "convertUmdToMarkdown" in source
    assert "convertMarkdownToUmd" in source


def _run_extension_export(folder, mode, source_path, content=None):
    node = shutil.which("node")
    script = folder / "run_export.js"
    script.write_text(
        "const ext = require(process.argv[2]);\n"
        "const mode = process.argv[3];\n"
        "if (mode === 'umd') {\n"
        "  process.stdout.write(ext.exportMarkdownFile(process.argv[4], process.argv[5]));\n"
        "} else {\n"
        "  process.stdout.write(ext.exportUmdFile(process.argv[4], process.argv[5]));\n"
        "}\n",
        encoding="utf-8",
    )
    args = [node, str(script), str(EXTENSION_JS), mode, str(source_path)]
    if content is not None:
        args.append(content)
    return subprocess.run(args, capture_output=True, text=True, check=True, encoding="utf-8")


@pytest.mark.skipif(shutil.which("node") is None, reason="node is required for the JS parity check")
def test_extension_js_export_matches_the_python_exporter(folder):
    source = folder / "relatorio.umd"
    source.write_text(VISUAL_UMD + "\n" + NESTED_UMD + "\n" + TEXT_UMD, encoding="utf-8")

    result = _run_extension_export(folder, "md", source)

    output = Path(result.stdout.strip())
    assert output == folder / "relatorio.md"
    assert output.exists()
    assert output.read_text(encoding="utf-8") == export_to_markdown(
        source.read_text(encoding="utf-8")
    )
    assert source.read_text(encoding="utf-8") == VISUAL_UMD + "\n" + NESTED_UMD + "\n" + TEXT_UMD


@pytest.mark.skipif(shutil.which("node") is None, reason="node is required for the JS parity check")
def test_extension_js_converts_every_example_like_python(folder):
    for example in sorted(EXAMPLES.glob("*.umd")):
        source = folder / example.name
        text = example.read_text(encoding="utf-8")
        source.write_text(text, encoding="utf-8")

        result = _run_extension_export(folder, "md", source)

        output = Path(result.stdout.strip())
        assert output == source.with_suffix(".md")
        assert output.read_text(encoding="utf-8") == export_to_markdown(text)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is required for the JS parity check")
def test_extension_js_exports_markdown_to_umd_like_python(folder):
    source = folder / "notes.md"
    source.write_text(FULL_UMD, encoding="utf-8")

    result = _run_extension_export(folder, "umd", source)

    output = Path(result.stdout.strip())
    assert output == folder / "notes.umd"
    assert output.exists()
    assert output.read_text(encoding="utf-8") == export_to_umd(FULL_UMD)
    assert source.read_text(encoding="utf-8") == FULL_UMD


@pytest.mark.skipif(shutil.which("node") is None, reason="node is required for the JS parity check")
def test_extension_js_converts_markdown_examples_like_python(folder):
    for example in (ROOT / "README.md", ROOT / "docs" / "TUTORIAL.md", EXAMPLES / "exemplos.md"):
        text = example.read_text(encoding="utf-8")
        source = folder / example.name
        source.write_text(text, encoding="utf-8")

        result = _run_extension_export(folder, "umd", source)

        output = Path(result.stdout.strip())
        assert output == source.with_suffix(".umd")
        assert output.read_text(encoding="utf-8") == export_to_umd(text)


def test_both_exported_formats_render_in_the_umd_editor():
    playwright_api = pytest.importorskip(
        "playwright.sync_api", reason="playwright is required to render the exported documents"
    )
    documents = {
        "exported .md": (export_to_markdown(FULL_UMD), 2),
        "exported .umd": (export_to_umd(FULL_UMD), 1),
    }

    with playwright_api.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1200, "height": 900})
            page_errors: list[str] = []
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.goto(EDITOR_HTML.as_uri())

            for label, (document, min_quotes) in documents.items():
                page.evaluate("(text) => renderDocument(text)", document)

                root = page.locator("#editor-page")
                assert root.inner_text().strip(), f"{label} rendered empty"
                assert page.locator("#editor-page h1").count() >= 1, label
                assert page.locator("#editor-page table.notion-table").count() >= 2, label
                assert (
                    page.locator("#editor-page blockquote.notion-quote").count() >= min_quotes
                ), label
                assert page.locator("#editor-page .notion-code-block").count() >= 1, label
                assert page.locator("#editor-page .notion-todo-checkbox").count() >= 2, label
                assert page_errors == [], f"{label}: {page_errors}"
        finally:
            browser.close()
