import base64
import http.server
import json
import re
import subprocess
import threading
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

import pytest
from playwright.sync_api import sync_playwright

import app as umd_app


def _extract_initial_b64(html: str) -> str:
    m = re.search(r'const\s+INITIAL_CONTENT_B64\s*=\s*"([^"]+)"', html)
    if m:
        return m.group(1)
    # Fallback: search for base64 of known content or __INITIAL_CONTENT_BASE64__ replacement
    return ""


def test_python_app_server_serves_updated_content_after_save():
    """Editing a .umd file via /api/save and reloading the page must show the new version, not the previous one."""
    tmp_dir = tempfile.mkdtemp()
    try:
        tmp_path = Path(tmp_dir)
        umd_file = tmp_path / "doc.umd"
        umd_file.write_text("# Original Title\n\nOriginal paragraph.\n", encoding="utf-8")

        bridge = umd_app.UmdBridge(umd_file)
        handler_cls = umd_app.make_handler(umd_file, bridge)

        server = http.server.HTTPServer(("127.0.0.1", 0), handler_cls)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            url = f"http://127.0.0.1:{port}/"
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page()
                page.goto(url)

                # Verify initial content is rendered
                assert "Original Title" in page.locator("#editor-page").inner_text()

                # Edit text in the editor
                heading = page.locator("#editor-page h1").first
                heading.click()
                page.keyboard.press("End")
                page.keyboard.type(" Edited")

                # Wait for debounced save (120ms) + network
                page.wait_for_timeout(400)

                # Verify file on disk was updated
                assert "Original Title Edited" in umd_file.read_text(encoding="utf-8")

                # Go back / reload the page
                page.reload()

                # Must show the updated version, NOT the previous version
                assert "Original Title Edited" in page.locator("#editor-page").inner_text()
                browser.close()
        finally:
            server.server_close()
    finally:
        import shutil
        shutil.rmtree(tmp_dir, ignore_errors=True)


def test_vscode_extension_saves_document_on_edit():
    """VS Code extension must applyEdit AND save the document when receiving 'edit' from webview."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
    ext_path = Path(__file__).resolve().parent.parent / "vs_code_extension" / "extension.js"
    node_script = f"""
const assert = require('assert');
const Module = require('module');
const path = require('path');

let applyEditCalled = false;
let saveCalled = false;
let messageHandler = null;

const vscodeMock = {{
    Uri: {{
        file: (p) => ({{ fsPath: p, toString: () => 'file://' + p }})
    }},
    Range: class {{
        constructor(s, e) {{ this.start = s; this.end = e; }}
    }},
    WorkspaceEdit: class {{
        replace(uri, range, text) {{ this.uri = uri; this.range = range; this.text = text; }}
    }},
    workspace: {{
        workspaceFolders: [],
        onDidChangeTextDocument: () => ({{ dispose: () => {{}} }}),
        applyEdit: async (edit) => {{
            applyEditCalled = true;
            return true;
        }}
    }},
    window: {{
        registerCustomEditorProvider: () => ({{ dispose: () => {{}} }}),
        showErrorMessage: () => {{}}
    }},
    commands: {{
        registerCommand: () => ({{ dispose: () => {{}} }})
    }}
}};

const origLoad = Module._load;
Module._load = function(request, parent, isMain) {{
    if (request === 'vscode') return vscodeMock;
    return origLoad.apply(this, arguments);
}};

const ext = require({json.dumps(str(ext_path))});

(async () => {{
    let registeredProvider = null;
    vscodeMock.window.registerCustomEditorProvider = (id, provider) => {{
        if (id === 'umd.editor') registeredProvider = provider;
        return {{ dispose: () => {{}} }};
    }};
    ext.activate({{ subscriptions: [] }});

    const doc = {{
        uri: vscodeMock.Uri.file({json.dumps(str(tmp_path / "test.umd"))}),
        getText: () => '# Old\\n',
        positionAt: (offset) => ({{ line: 0, character: offset }}),
        save: async () => {{
            saveCalled = true;
            return true;
        }}
    }};

    const webviewPanel = {{
        webview: {{
            options: {{}},
            html: '',
            asWebviewUri: (u) => u,
            postMessage: () => {{}},
            onDidReceiveMessage: (cb) => {{ messageHandler = cb; return {{ dispose: () => {{}} }}; }}
        }},
        onDidDispose: () => {{}}
    }};

    await registeredProvider.resolveCustomTextEditor(doc, webviewPanel, {{}});
    assert(messageHandler, 'onDidReceiveMessage handler must be registered');

    await messageHandler({{ type: 'edit', text: '# New\\n' }});
    // Wait a tick for promise chain
    await new Promise(r => setTimeout(r, 50));

    assert.strictEqual(applyEditCalled, true, 'applyEdit must be called');
    assert.strictEqual(saveCalled, true, 'document.save() must be called so changes persist');
    process.exit(0);
}})().catch(err => {{
    console.error(err);
    process.exit(1);
}});
"""
    res = subprocess.run(["node", "-e", node_script], capture_output=True, text=True)
    assert res.returncode == 0, f"Node test failed:\nSTDOUT:{res.stdout}\nSTDERR:{res.stderr}"
