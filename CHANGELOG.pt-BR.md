# Changelog

## [0.1.2] — 30/11/2026

### Adicionado
- **Export .md**: clique com o botão direito em qualquer `.umd` (Explorer, editor ou aba) → **Export .md** para gravar um arquivo Markdown padrão ao lado do original. Converte todos os componentes visuais (cards/columns aninhados, gráficos, tabelas, pipelines, progresso, callouts, tarefas, imagens) e spans de estilo inline em GFM portátil.
- **Export .umd**: clique com o botão direito em qualquer `.md`/`.markdown` → **Export .umd** para criar o `.umd` correspondente na mesma pasta do original.
- CLI: `umd export-md` e `umd export-umd`, ambos gravando ao lado do arquivo de origem por padrão e aceitando `-o/--out`.
- Novo `tests/test_export_md.py` (35 testes): todos os elementos visuais e textuais nos dois sentidos, componentes aninhados, alinhamento de tabelas/pipes escapados, CRLF, idempotência, CLI, declarações de menu do VS Code, paridade JS ↔ Python e renderização dos dois formatos exportados. 137 testes no total.

### Corrigido
- Componentes aninhados não vazam mais tags UMD cruas no Markdown exportado, `[COLUMNS]` com cards de múltiplas linhas exporta como blocos legíveis em vez de uma única célula escapada, e blocos `[TABLE]`/`[CHART]` vazios mantêm o título.

---

## [0.0.9] — não lançado

### Testes
- 100 testes, todos passando localmente: parser, renderização, roundtrip, segurança, edição, gráficos, CLI, E2E de navegador, fuzzing e guardas de performance.
- Cobertura 76,07% (branch), limite >= 75%.
- Adicionada suíte Playwright em `tests/e2e/` para o `editor.html` (render/serialize, inserção de bloco, edição, undo/redo, tema, gráficos, tabelas e imagens).
- Adicionado `tests/test_fuzz.py` com Hypothesis (o parser nunca lança exceção com entrada arbitrária e o texto-fonte é preservado).
- Adicionados `tests/test_performance.py` e `benchmarks/bench_parse.py` com baseline registrado (`benchmarks/baseline.json`).

### Qualidade
- Adicionado workflow de CI com matriz Python e upload de cobertura.
- Adicionado workflow dedicado de E2E (instala Chromium + `pytest tests/e2e`).
- Adicionado workflow semanal/manual de mutation testing (mutmut no Linux).
- Adicionada configuração ruff e hooks de pre-commit.
- Adicionada documentação de estratégia de testes, contribuição, segurança e changelog (versões em inglês + pt-BR).
- Adicionado README.pt-BR.md como versão separada em português.

---

English version: [CHANGELOG.md](CHANGELOG.md)
