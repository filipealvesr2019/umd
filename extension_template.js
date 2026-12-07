let vscode = null;
try {
    vscode = require('vscode');
} catch (_) {
    // Allows importing pure conversion helpers in Node.js tests without VS Code host
}
const fs = require('fs');
const path = require('path');

const FENCE_RE = /^[ \t]*(`{3,}|~{3,})/;
const OPEN_TAG_RE = /^[ \t]*\[([A-Za-z][A-Za-z0-9_-]*)((?:\s+[^\]]*)?)\s*(\/?)\][ \t]*$/;
const ATTR_RE = /([A-Za-z_][A-Za-z0-9_-]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"']+)))?/g;
const NUM_RE = /^-?\d+(?:\.\d+)?$/;
const ALIGN_CELL_RE = /^:?-{3,}:?$/;
const SPAN_RE = /<span\b[^>]*>([\s\S]*?)<\/span>/gi;
const TASK_LINE_RE = /^\s*[-*+]\s+\[[ xX]\]/;

const KNOWN_COMPONENTS = new Set([
    'COLUMNS', 'CARD', 'PIPELINE', 'CHART', 'TABLE',
    'PROGRESS', 'CALLOUT', 'TASKS', 'IMAGE'
]);
const SELF_CLOSING_COMPONENTS = new Set(['PROGRESS', 'IMAGE']);

function parseAttrs(attrStr) {
    const attrs = {};
    if (!attrStr) return attrs;
    ATTR_RE.lastIndex = 0;
    let m;
    while ((m = ATTR_RE.exec(attrStr)) !== null) {
        const key = m[1].toLowerCase();
        const val = m[2] !== undefined ? m[2] : (m[3] !== undefined ? m[3] : (m[4] !== undefined ? m[4] : 'true'));
        attrs[key] = val;
    }
    return attrs;
}

function stripInlineSpans(text) {
    const parts = text.split(/(`+[^`]*`+)/);
    for (let i = 0; i < parts.length; i += 2) {
        let seg = parts[i];
        while (true) {
            const updated = seg.replace(SPAN_RE, '$1');
            if (updated === seg) break;
            seg = updated;
        }
        parts[i] = seg;
    }
    return parts.join('');
}

function escapeTableCell(cell) {
    return stripInlineSpans((cell || '').trim()).replace(/(?<!\\)\|/g, '\\|');
}

function splitPipeRow(line) {
    let stripped = line.trim();
    if (stripped.startsWith('|')) stripped = stripped.slice(1);
    if (stripped.endsWith('|') && !stripped.endsWith('\\|')) stripped = stripped.slice(0, -1);
    const cells = [];
    let buf = '';
    for (let i = 0; i < stripped.length; i++) {
        const ch = stripped[i];
        if (ch === '\\' && i + 1 < stripped.length && stripped[i + 1] === '|') {
            buf += '\\|';
            i += 1;
            continue;
        }
        if (ch === '|') {
            cells.push(buf.trim());
            buf = '';
        } else {
            buf += ch;
        }
    }
    cells.push(buf.trim());
    return cells;
}

function formatBlockquote(header, body) {
    const out = [];
    if (header) out.push(`> **${header}**`);
    const bodyText = stripInlineSpans(body.trim());
    if (bodyText) {
        if (header) out.push('>');
        for (const line of bodyText.split('\n')) {
            const r = line.replace(/\s+$/, '');
            out.push(r ? `> ${r}` : '>');
        }
    }
    return out.join('\n');
}

function renderTable(attrs, body) {
    const title = (attrs.title || '').trim();
    const rawLines = body.split('\n').map(l => l.trim()).filter(Boolean);
    if (!rawLines.length) return title ? `**${title}**` : '';
    const rows = rawLines.map(splitPipeRow);
    const headers = rows[0].map(stripInlineSpans);
    const colCount = headers.length;
    const out = [];
    if (title) {
        out.push(`**${title}**`, '');
    }
    out.push('| ' + headers.join(' | ') + ' |');

    let dataStart = 1;
    if (rows.length > 1 && rows[1].some(c => c.trim()) && rows[1].every(c => !c.trim() || ALIGN_CELL_RE.test(c.trim()))) {
        const align = rows[1].slice(0, colCount);
        while (align.length < colCount) align.push('---');
        out.push('| ' + align.join(' | ') + ' |');
        dataStart = 2;
    } else {
        out.push('| ' + Array(colCount).fill('---').join(' | ') + ' |');
    }

    for (let i = dataStart; i < rows.length; i++) {
        const padded = rows[i].slice(0, colCount).map(stripInlineSpans);
        while (padded.length < colCount) padded.push('');
        out.push('| ' + padded.join(' | ') + ' |');
    }
    return out.join('\n');
}

function renderChart(attrs, body) {
    const title = (attrs.title || '').trim();
    const rawLines = body.split('\n').map(l => l.trim()).filter(Boolean);
    if (!rawLines.length) return title ? `**${title}**` : '';
    let seriesNames = null;
    let idx = 0;

    if (rawLines[0].toUpperCase().startsWith('SERIES:')) {
        const seriesPart = rawLines[0].slice(rawLines[0].indexOf(':') + 1).trim();
        seriesNames = seriesPart.split('|').map(s => s.trim()).filter(Boolean);
        idx = 1;
    }

    const dataLines = [];
    for (let i = idx; i < rawLines.length; i++) {
        const parts = splitPipeRow(rawLines[i]);
        if (parts.length) dataLines.push(parts);
    }

    if (!dataLines.length) return title ? `**${title}**` : '';

    let headers;
    let rows;
    if (seriesNames && seriesNames.length) {
        headers = ['Category', ...seriesNames];
        rows = dataLines;
    } else if (
        dataLines.length > 1 &&
        dataLines[0].length >= 3 &&
        dataLines[0].slice(1).every(v => !NUM_RE.test(v.replace(/%$/, '').trim()))
    ) {
        headers = dataLines[0];
        rows = dataLines.slice(1);
    } else {
        const maxCols = Math.max(...dataLines.map(r => r.length));
        if (maxCols <= 2) {
            headers = ['Item', 'Value'];
        } else {
            headers = ['Category', ...Array.from({ length: maxCols - 1 }, (_, k) => `Series ${k + 1}`)];
        }
        rows = dataLines;
    }

    const colCount = headers.length;
    const align = ['---', ...Array(colCount - 1).fill('---:')];
    const out = [];
    if (title) {
        out.push(`**${title}**`, '');
    }
    out.push('| ' + headers.map(escapeTableCell).join(' | ') + ' |');
    out.push('| ' + align.join(' | ') + ' |');
    for (const row of rows) {
        const padded = row.slice(0, colCount).map(escapeTableCell);
        while (padded.length < colCount) padded.push('');
        out.push('| ' + padded.join(' | ') + ' |');
    }
    return out.join('\n');
}

function renderPipeline(attrs, body) {
    const rawLines = body.split('\n').map(l => l.trim()).filter(Boolean);
    if (!rawLines.length) return '';
    const out = [];
    const title = (attrs.title || '').trim();
    if (title) {
        out.push(`**${title}**`, '');
    }
    for (const line of rawLines) {
        const steps = line.split(/\s*(?:->|→)\s*/).map(s => s.trim()).filter(Boolean);
        if (steps.length) {
            out.push(steps.map(s => `\`${stripInlineSpans(s)}\``).join(' → '));
        }
    }
    return out.join('\n');
}

function renderProgress(attrs) {
    const label = (attrs.label || '').trim();
    const rawVal = (attrs.value !== undefined ? String(attrs.value) : '0').trim();
    const rawMax = (attrs.max !== undefined ? String(attrs.max) : '100').trim();
    const valNum = Number(rawVal);
    const maxNum = Number(rawMax);
    let pctStr = '';
    if (!Number.isNaN(valNum) && !Number.isNaN(maxNum)) {
        const pct = Math.max(0, Math.min(100, maxNum > 0 ? (valNum / maxNum) * 100 : 0));
        pctStr = Math.abs(pct - Math.round(pct)) < 1e-6 ? `${Math.round(pct)}%` : `${pct.toFixed(1)}%`;
    }
    const prefix = label ? `**${label}:** ` : '';
    return pctStr ? `${prefix}${rawVal}/${rawMax} (${pctStr})` : `${prefix}${rawVal}/${rawMax}`;
}

function renderImage(attrs) {
    const src = (attrs.src || '').trim();
    const alt = (attrs.alt || '').trim();
    const caption = (attrs.caption || '').trim();
    if (!src) return '';
    let md = `![${alt}](${src})`;
    if (caption) md += `\n\n*${caption}*`;
    return md;
}

function renderCallout(attrs, body) {
    const title = (attrs.title || '').trim();
    const tone = (attrs.tone || 'note').trim();
    const header = title || (tone.charAt(0).toUpperCase() + tone.slice(1));
    return formatBlockquote(header, convertLines(body.split('\n')));
}

function renderCard(attrs, body) {
    const title = (attrs.title || '').trim();
    return formatBlockquote(title, convertLines(body.split('\n')));
}

function renderTasks(attrs, body) {
    const rawLines = body.split('\n').map(l => l.trim()).filter(Boolean);
    if (!rawLines.length) return '';
    const out = [];
    const title = (attrs.title || '').trim();
    if (title) {
        out.push(`**${title}**`, '');
    }
    for (const line of rawLines) {
        const cleaned = stripInlineSpans(line);
        out.push(TASK_LINE_RE.test(cleaned) ? cleaned : `- [ ] ${cleaned}`);
    }
    return out.join('\n');
}

function findMatchingClose(lines, startIdx, tagName) {
    let depth = 1;
    const escaped = tagName.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const closeRe = new RegExp(`^[ \\t]*\\[/${escaped}\\][ \\t]*$`, 'i');
    let inFence = false;
    let fenceChar = '';
    let fenceLen = 0;

    for (let idx = startIdx; idx < lines.length; idx++) {
        const line = lines[idx];
        const fenceMatch = line.match(FENCE_RE);
        if (fenceMatch) {
            const marker = fenceMatch[1];
            if (!inFence) {
                inFence = true;
                fenceChar = marker[0];
                fenceLen = marker.length;
            } else if (marker[0] === fenceChar && marker.length >= fenceLen && !line.trim().slice(marker.length).trim()) {
                inFence = false;
            }
            continue;
        }
        if (inFence) continue;

        if (closeRe.test(line)) {
            depth -= 1;
            if (depth === 0) return idx;
            continue;
        }

        const openMatch = line.match(OPEN_TAG_RE);
        if (openMatch && openMatch[1].toUpperCase() === tagName && openMatch[3] !== '/') {
            depth += 1;
        }
    }
    return -1;
}

function extractCardsOnly(body) {
    const lines = body.split('\n');
    const cards = [];
    let i = 0;
    while (i < lines.length) {
        if (!lines[i].trim()) {
            i += 1;
            continue;
        }
        const m = lines[i].match(OPEN_TAG_RE);
        if (!m || m[1].toUpperCase() !== 'CARD' || m[3] === '/') return null;
        const attrs = parseAttrs(m[2]);
        const closeIdx = findMatchingClose(lines, i + 1, 'CARD');
        if (closeIdx === -1) return null;
        cards.push([attrs, lines.slice(i + 1, closeIdx).join('\n')]);
        i = closeIdx + 1;
    }
    return cards.length ? cards : null;
}

function renderColumns(body) {
    const cards = extractCardsOnly(body);
    if (cards) {
        const convertedCards = cards.map(([attrs, cardBody]) => [attrs, convertLines(cardBody.split('\n'))]);
        const nonEmpty = convertedCards.map(([, converted]) =>
            converted.split('\n').map(l => l.trim()).filter(Boolean)
        );
        if (nonEmpty.every(lines => lines.length <= 1)) {
            const headers = cards.map(([attrs]) => escapeTableCell(attrs.title || 'Metric'));
            const values = nonEmpty.map(lines => lines.map(escapeTableCell).join(' — '));
            return [
                '| ' + headers.join(' | ') + ' |',
                '| ' + headers.map(() => '---').join(' | ') + ' |',
                '| ' + values.join(' | ') + ' |',
            ].join('\n');
        }
        const blocks = [];
        for (const [attrs, converted] of convertedCards) {
            const title = (attrs.title || '').trim();
            const content = converted.trim();
            if (title && content) blocks.push(`**${title}**\n\n${content}`);
            else if (title || content) blocks.push(title || content);
        }
        return blocks.join('\n\n');
    }
    return convertLines(body.split('\n'));
}

function normalizeBlankLines(chunks) {
    const cleaned = [];
    let inFence = false;
    let fenceChar = '';
    let fenceLen = 0;
    let blankRun = 0;

    for (const chunk of chunks) {
        for (const line of chunk.split('\n')) {
            const fenceMatch = line.match(FENCE_RE);
            if (fenceMatch) {
                const marker = fenceMatch[1];
                if (!inFence) {
                    inFence = true;
                    fenceChar = marker[0];
                    fenceLen = marker.length;
                } else if (marker[0] === fenceChar && marker.length >= fenceLen && !line.trim().slice(marker.length).trim()) {
                    inFence = false;
                }
                blankRun = 0;
                cleaned.push(line);
                continue;
            }
            if (inFence) {
                cleaned.push(line);
                continue;
            }
            if (!line.trim()) {
                blankRun += 1;
                if (blankRun <= 1 && cleaned.length) {
                    cleaned.push('');
                }
            } else {
                blankRun = 0;
                cleaned.push(line);
            }
        }
    }

    while (cleaned.length && !cleaned[cleaned.length - 1].trim()) {
        cleaned.pop();
    }
    return cleaned.length ? cleaned.join('\n') + '\n' : '';
}

function convertLines(lines) {
    const output = [];
    let inFence = false;
    let fenceChar = '';
    let fenceLen = 0;
    let i = 0;

    while (i < lines.length) {
        const line = lines[i];
        const fenceMatch = line.match(FENCE_RE);
        if (fenceMatch) {
            const marker = fenceMatch[1];
            if (!inFence) {
                inFence = true;
                fenceChar = marker[0];
                fenceLen = marker.length;
            } else if (marker[0] === fenceChar && marker.length >= fenceLen && !line.trim().slice(marker.length).trim()) {
                inFence = false;
            }
            output.push(line);
            i += 1;
            continue;
        }
        if (inFence) {
            output.push(line);
            i += 1;
            continue;
        }

        const openMatch = line.match(OPEN_TAG_RE);
        if (openMatch) {
            const tag = openMatch[1].toUpperCase();
            if (KNOWN_COMPONENTS.has(tag)) {
                const attrs = parseAttrs(openMatch[2]);
                const isSelfClosing = openMatch[3] === '/' || SELF_CLOSING_COMPONENTS.has(tag);
                if (isSelfClosing) {
                    const rendered = tag === 'PROGRESS'
                        ? renderProgress(attrs)
                        : tag === 'IMAGE'
                            ? renderImage(attrs)
                            : '';
                    if (rendered) output.push(rendered);
                    i += 1;
                    continue;
                }

                const closeIdx = findMatchingClose(lines, i + 1, tag);
                if (closeIdx !== -1) {
                    const body = lines.slice(i + 1, closeIdx).join('\n');
                    let rendered = '';
                    if (tag === 'COLUMNS') rendered = renderColumns(body);
                    else if (tag === 'CARD') rendered = renderCard(attrs, body);
                    else if (tag === 'PIPELINE') rendered = renderPipeline(attrs, body);
                    else if (tag === 'CHART') rendered = renderChart(attrs, body);
                    else if (tag === 'TABLE') rendered = renderTable(attrs, body);
                    else if (tag === 'CALLOUT') rendered = renderCallout(attrs, body);
                    else if (tag === 'TASKS') rendered = renderTasks(attrs, body);
                    else rendered = convertLines(lines.slice(i + 1, closeIdx));
                    if (rendered) output.push(rendered);
                    i = closeIdx + 1;
                    continue;
                }
            }
        }

        output.push(stripInlineSpans(line));
        i += 1;
    }

    return normalizeBlankLines(output);
}

function convertUmdToMarkdown(source) {
    const normalized = String(source || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
    return convertLines(normalized.split('\n'));
}

function convertMarkdownToUmd(source) {
    return String(source || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n');
}

function exportUmdFile(umdFsPath, sourceOverride) {
    const content = sourceOverride !== undefined
        ? sourceOverride
        : fs.readFileSync(umdFsPath, 'utf8');
    const parsed = path.parse(umdFsPath);
    const outPath = path.join(parsed.dir, `${parsed.name}.md`);
    const markdown = convertUmdToMarkdown(content);
    fs.writeFileSync(outPath, markdown, 'utf8');
    return outPath;
}

function exportMarkdownFile(mdFsPath, sourceOverride) {
    const content = sourceOverride !== undefined
        ? sourceOverride
        : fs.readFileSync(mdFsPath, 'utf8');
    const parsed = path.parse(mdFsPath);
    const outPath = path.join(parsed.dir, `${parsed.name}.umd`);
    const umd = convertMarkdownToUmd(content);
    fs.writeFileSync(outPath, umd, 'utf8');
    return outPath;
}

function resolveTargetUri(uri) {
    return (
        uri ||
        (vscode.window.activeTextEditor && vscode.window.activeTextEditor.document.uri) ||
        (vscode.window.tabGroups &&
            vscode.window.tabGroups.activeTabGroup &&
            vscode.window.tabGroups.activeTabGroup.activeTab &&
            vscode.window.tabGroups.activeTabGroup.activeTab.input &&
            vscode.window.tabGroups.activeTabGroup.activeTab.input.uri)
    );
}

function registerExportCommand(command, exportFn) {
    return vscode.commands.registerCommand(command, async (uri) => {
        const targetUri = resolveTargetUri(uri);
        if (!targetUri || targetUri.scheme !== 'file') return;
        try {
            const openDoc = vscode.workspace.textDocuments.find(
                d => d.uri.toString() === targetUri.toString()
            );
            const sourceText = openDoc ? openDoc.getText() : undefined;
            const outPath = exportFn(targetUri.fsPath, sourceText);
            const action = await vscode.window.showInformationMessage(
                `Exported ${path.basename(outPath)}`,
                'Open File'
            );
            if (action === 'Open File') {
                const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(outPath));
                await vscode.window.showTextDocument(doc);
            }
        } catch (err) {
            vscode.window.showErrorMessage(`Failed to export: ${err.message || err}`);
        }
    });
}

function activate(context) {
    const provider = new UmdEditorProvider(context);
    const opts = {
        webviewOptions: { retainContextWhenHidden: true },
        supportsMultipleEditorsPerDocument: false
    };
    context.subscriptions.push(
        vscode.window.registerCustomEditorProvider('umd.editor', provider, opts),
        vscode.window.registerCustomEditorProvider('umd.markdownEditor', provider, opts),
        vscode.commands.registerCommand('umd.openWithUmd', async (uri) => {
            const targetUri = resolveTargetUri(uri);
            if (!targetUri) return;
            await vscode.commands.executeCommand('vscode.openWith', targetUri, 'umd.markdownEditor');
        }),
        registerExportCommand('umd.exportMd', exportUmdFile),
        registerExportCommand('umd.exportUmd', exportMarkdownFile)
    );
}

class UmdEditorProvider {
    constructor(context) {
        this.context = context;
    }

    async resolveCustomTextEditor(document, webviewPanel, token) {
        const docDir = path.dirname(document.uri.fsPath);
        const roots = [vscode.Uri.file(docDir)];
        if (vscode.workspace.workspaceFolders) {
            for (const folder of vscode.workspace.workspaceFolders) {
                roots.push(folder.uri);
            }
        }
        const ensureResourceRoot = (dirPath) => {
            const norm = path.resolve(dirPath).toLowerCase();
            if (!roots.some(r => path.resolve(r.fsPath).toLowerCase() === norm)) {
                roots.push(vscode.Uri.file(dirPath));
                webviewPanel.webview.options = {
                    enableScripts: true,
                    localResourceRoots: roots,
                };
            }
        };
        webviewPanel.webview.options = {
            enableScripts: true,
            localResourceRoots: roots,
        };

        const docBaseUri = webviewPanel.webview.asWebviewUri(vscode.Uri.file(docDir)).toString();
        const htmlPath = path.join(__dirname, 'editor.html');
        const getHtml = () => {
            const template = fs.readFileSync(htmlPath, 'utf8');
            const initialContent = Buffer.from(document.getText(), 'utf8').toString('base64');
            return template
                .replace('__INITIAL_CONTENT_BASE64__', initialContent)
                .replace('__DOC_BASE_URI__', docBaseUri);
        };

        webviewPanel.webview.html = getHtml();

        let isInternalEdit = false;
        let lastAppliedText = document.getText();

        function updateWebview() {
            const currentText = document.getText();
            if (currentText === lastAppliedText) {
                return;
            }
            lastAppliedText = currentText;
            webviewPanel.webview.postMessage({
                type: 'update',
                text: currentText,
                uri: document.uri.toString()
            });
        }

        const changeDocSubscription = vscode.workspace.onDidChangeTextDocument(e => {
            if (e.document.uri.toString() === document.uri.toString()) {
                if (!isInternalEdit) {
                    updateWebview();
                }
            }
        });

        let watcher = null;
        try {
            watcher = fs.watch(htmlPath, () => {
                try {
                    webviewPanel.webview.html = getHtml();
                } catch (err) {}
            });
        } catch (err) {}

        webviewPanel.onDidDispose(() => {
            changeDocSubscription.dispose();
            if (watcher) watcher.close();
        });

        const MIME_BY_EXT = {
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.gif': 'image/gif',
            '.webp': 'image/webp',
            '.svg': 'image/svg+xml',
            '.bmp': 'image/bmp',
            '.avif': 'image/avif',
        };
        const fileToDataUri = (absPath) => {
            const ext = path.extname(absPath).toLowerCase();
            const mime = MIME_BY_EXT[ext] || 'application/octet-stream';
            const b64 = fs.readFileSync(absPath).toString('base64');
            return `data:${mime};base64,${b64}`;
        };

        const fetchUrlBuffer = (urlStr, redirectsLeft = 5) => new Promise((resolve, reject) => {
            const httpMod = urlStr.startsWith('https:') ? require('https') : require('http');
            const req = httpMod.get(urlStr, {
                headers: { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36' }
            }, (res) => {
                if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location && redirectsLeft > 0) {
                    const nextUrl = new URL(res.headers.location, urlStr).toString();
                    res.resume();
                    return fetchUrlBuffer(nextUrl, redirectsLeft - 1).then(resolve, reject);
                }
                if (res.statusCode < 200 || res.statusCode >= 300) {
                    res.resume();
                    return reject(new Error('HTTP ' + res.statusCode));
                }
                const chunks = [];
                res.on('data', c => chunks.push(c));
                res.on('end', () => resolve({
                    contentType: (res.headers['content-type'] || '').split(';')[0].trim().toLowerCase(),
                    buffer: Buffer.concat(chunks),
                    finalUrl: urlStr,
                }));
            });
            req.on('error', reject);
            req.setTimeout(10000, () => { req.destroy(new Error('timeout')); });
        });

        const resolveRemoteImage = async (rawUrl) => {
            const first = await fetchUrlBuffer(rawUrl);
            if (first.contentType.startsWith('image/')) {
                return `data:${first.contentType};base64,${first.buffer.toString('base64')}`;
            }
            if (first.contentType.includes('html')) {
                const html = first.buffer.toString('utf8');
                const ogMatch =
                    html.match(/<meta[^>]+property=["']og:image["'][^>]+content=["']([^"']+)["']/i) ||
                    html.match(/<meta[^>]+content=["']([^"']+)["'][^>]+property=["']og:image["']/i) ||
                    html.match(/<meta[^>]+name=["']twitter:image["'][^>]+content=["']([^"']+)["']/i) ||
                    html.match(/<meta[^>]+content=["']([^"']+)["'][^>]+name=["']twitter:image["']/i);
                if (ogMatch && ogMatch[1]) {
                    const imgUrl = new URL(ogMatch[1].replace(/&amp;/g, '&'), first.finalUrl).toString();
                    const imgRes = await fetchUrlBuffer(imgUrl);
                    if (imgRes.contentType.startsWith('image/')) {
                        return `data:${imgRes.contentType};base64,${imgRes.buffer.toString('base64')}`;
                    }
                    return imgUrl;
                }
            }
            return null;
        };

        webviewPanel.webview.onDidReceiveMessage(async e => {
            switch (e.type) {
                case 'ready':
                    updateWebview();
                    return;
                case 'pick-image': {
                    const selected = await vscode.window.showOpenDialog({
                        canSelectMany: false,
                        openLabel: 'Open Image',
                        defaultUri: vscode.Uri.file(docDir),
                        filters: {
                            Images: ['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp', 'avif']
                        }
                    });
                    if (!selected || !selected.length) return;
                    const chosenUri = selected[0];
                    const chosenPath = chosenUri.fsPath;
                    let relPath = path.relative(docDir, chosenPath);
                    let storedSrc = chosenPath.replace(/\\/g, '/');
                    if (relPath && !path.isAbsolute(relPath) && !relPath.startsWith('..\\..\\..\\..')) {
                        storedSrc = relPath.replace(/\\/g, '/');
                        if (!storedSrc.startsWith('.')) {
                            storedSrc = './' + storedSrc;
                        }
                    }
                    let displaySrc = '';
                    try {
                        displaySrc = fileToDataUri(chosenPath);
                    } catch (err) {
                        ensureResourceRoot(path.dirname(chosenPath));
                        displaySrc = webviewPanel.webview.asWebviewUri(chosenUri).toString();
                    }
                    webviewPanel.webview.postMessage({
                        type: 'image-picked',
                        requestId: e.requestId,
                        src: storedSrc,
                        webviewSrc: displaySrc,
                        alt: path.parse(chosenPath).name,
                    });
                    return;
                }
                case 'resolve-image': {
                    const rawSrc = (e.src || '').trim();
                    if (!rawSrc) {
                        webviewPanel.webview.postMessage({ type: 'image-resolved', requestId: e.requestId, webviewSrc: null });
                        return;
                    }
                    if (/^https?:\/\//i.test(rawSrc)) {
                        let resolved = null;
                        try {
                            resolved = await resolveRemoteImage(rawSrc);
                        } catch (err) {}
                        webviewPanel.webview.postMessage({
                            type: 'image-resolved',
                            requestId: e.requestId,
                            webviewSrc: resolved,
                        });
                        return;
                    }
                    const absPath = path.isAbsolute(rawSrc) ? rawSrc : path.resolve(docDir, rawSrc);
                    let localResolved = null;
                    if (fs.existsSync(absPath)) {
                        try {
                            localResolved = fileToDataUri(absPath);
                        } catch (err) {}
                    }
                    webviewPanel.webview.postMessage({
                        type: 'image-resolved',
                        requestId: e.requestId,
                        webviewSrc: localResolved,
                    });
                    return;
                }
                case 'edit':
                    lastAppliedText = e.text;
                    isInternalEdit = true;
                    const edit = new vscode.WorkspaceEdit();
                    const fullRange = new vscode.Range(
                        document.positionAt(0),
                        document.positionAt(document.getText().length)
                    );
                    edit.replace(document.uri, fullRange, e.text);
                    vscode.workspace.applyEdit(edit).then(async (applied) => {
                        if (applied) {
                            try {
                                await document.save();
                            } catch (err) {}
                        }
                        setTimeout(() => {
                            isInternalEdit = false;
                        }, 100);
                    });
                    return;
            }
        });
    }
}

function deactivate() {}

module.exports = {
    activate,
    deactivate,
    convertUmdToMarkdown,
    convertMarkdownToUmd,
    exportUmdFile,
    exportMarkdownFile
};
