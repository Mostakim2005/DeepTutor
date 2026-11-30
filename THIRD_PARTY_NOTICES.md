# Third-party notices

DeepTutor is distributed under the Apache License 2.0. This file lists third-party code that ships inside the app, code that is adapted or vendored, and build/test-only tooling. Upstream license links are provided for every entry.

## Ships inside the app

| Component | License | Upstream | Why it is here |
| :--- | :--- | :--- | :--- |
| CSSwitch | MIT | [SuperJJ007/CSSwitch](https://github.com/SuperJJ007/CSSwitch) | Adapted PKCE loopback login, auth generation, and credential-update concepts for Codex OAuth |
| Hermes Agent | MIT | [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent) | Adapted Feishu/Lark and WeCom device-code bot registration concepts |
| thinking-orbs | MIT | [Jakubantalik/Libraries](https://github.com/Jakubantalik/Libraries) | Vendored `packages/thinking-orbs` source under `web/vendor/thinking-orbs/` for `currentColor` theming |
| dolanmiu/docx | MIT | [dolanmiu/docx](https://github.com/dolanmiu/docx) | Word (`.docx`) generation in `web/lib/export/docx-builder.ts` |
| pdf-lib | MIT | [Hopding/pdf-lib](https://github.com/Hopding/pdf-lib) | Downloadable PDF generation in `web/lib/export/pdf-builder.ts` |
| @pdf-lib/fontkit | MIT | [foliojs/fontkit](https://github.com/foliojs/fontkit) | Optional subsetted Unicode font embedding for PDF export |
| exceljs | MIT | [exceljs/exceljs](https://github.com/exceljs/exceljs) | In-app `.xlsx` preview rendering; not used by the export builder |
| docx-preview | Apache-2.0 | [VolodymyrBaydalka/docxjs](https://github.com/VolodymyrBaydalka/docxjs) | In-app Word document preview |
| KaTeX | MIT | [KaTeX/KaTeX](https://github.com/KaTeX/KaTeX) | Math rendering in chat and standalone HTML export |
| pdfjs-dist | Apache-2.0 | [mozilla/pdf.js](https://github.com/mozilla/pdf.js) | PDF reading and page rendering in the browser |
| LightRAG (HKUDS) | MIT | [HKUDS/LightRAG](https://github.com/HKUDS/LightRAG) | Local knowledge-graph retrieval backend |
| FastAPI | MIT | [fastapi/fastapi](https://github.com/fastapi/fastapi) | REST and WebSocket application boundary |
| Typer | MIT | [fastapi/typer](https://github.com/fastapi/typer) | CLI entry points |
| python-docx / openpyxl | MIT | [python-openxml/python-docx](https://github.com/python-openxml/python-docx) · [theorchard/openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) | Python-side document helpers used by upstream modules |

## Build / test only — not shipped

| Component | License | Upstream | Why it is here |
| :--- | :--- | :--- | :--- |
| Vitest | MIT | [vitest-dev/vitest](https://github.com/vitest-dev/vitest) | Frontend unit and snapshot tests |
| Playwright | Apache-2.0 | [microsoft/playwright](https://github.com/microsoft/playwright) | Browser interaction, accessibility, and visual audits |
| dependency-cruiser | MIT | [sverweij/dependency-cruiser](https://github.com/sverweij/dependency-cruiser) | Frontend import-boundary checks |
| ESLint | MIT | [eslint/eslint](https://github.com/eslint/eslint) | Frontend linting |
| TypeScript | Apache-2.0 | [microsoft/TypeScript](https://github.com/microsoft/TypeScript) | Type checking and compilation |
| jsPDF | MIT | [parallax/jsPDF](https://github.com/parallax/jsPDF) | Test fixtures that generate PDF inputs for the reading tests |
| jsPDF-AutoTable | MIT | [simonbengtsson/jsPDF-AutoTable](https://github.com/simonbengtsson/jsPDF-AutoTable) | Retained dependency; the export builder uses `pdf-lib` instead |
| Ruff | MIT | [astral-sh/ruff](https://github.com/astral-sh/ruff) | Python lint and format checks |
| pytest | MIT | [pytest-dev/pytest](https://github.com/pytest-dev/pytest) | Python test runner |
| import-linter | BSD-2-Clause | [seddonym/import-linter](https://github.com/seddonym/import-linter) | Python dependency-boundary checks |
| Bandit | Apache-2.0 | [PyCQA/bandit](https://github.com/PyCQA/bandit) | Python security linting |
| pre-commit | MIT | [pre-commit/pre-commit](https://github.com/pre-commit/pre-commit) | Local hook orchestration |

## Adapted and vendored code notices

### CSSwitch

- Project: [SuperJJ007/CSSwitch](https://github.com/SuperJJ007/CSSwitch)
- Source commit: `4e0af6ba7909dca22f1257b168172ecbe4af4836`
- License: MIT
- Copyright: Copyright (c) 2026 shanjunjie
- Adapted concepts: PKCE loopback login, auth generations, atomic credential updates, model-catalog cache invalidation, and redacted operation states.

DeepTutor's Codex OAuth support draws on these design concepts and implements them independently against DeepTutor's own settings directory, model catalog, and provider lifecycle.

```text
MIT License

Copyright (c) 2026 shanjunjie

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### Hermes Agent

- Project: [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent)
- Source commit: `7d6db4efb885856078e4d19f804035226df81e0d`
- License: MIT
- Copyright: Copyright (c) 2025 Nous Research
- Adapted concepts: Feishu/Lark device-code bot registration and the WeCom AI Bot QR creation flow, including their retry and terminal-error semantics.

DeepTutor implements these protocols with its own async HTTP service, in-memory session model, partner configuration merge, and Web administration interface.

```text
MIT License

Copyright (c) 2025 Nous Research

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### thinking-orbs

- Project: [Jakubantalik/Libraries](https://github.com/Jakubantalik/Libraries) (`packages/thinking-orbs`)
- Source commit: `3862ffa345217443b63696a8c331a0664eea4b04`
- License: MIT
- Copyright: Copyright (c) 2026 Jakub Antalik
- Vendored files: `web/vendor/thinking-orbs/`

DeepTutor vendors this package's source rather than depending on the published `thinking-orbs` npm package, so the dotted thought-orbs can take the host row's `currentColor` instead of a flat greyscale ramp. Local changes are listed at the top of `web/vendor/thinking-orbs/index.ts` and marked at each site.

```text
MIT License

Copyright (c) 2026 Jakub Antalik

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### MIT document libraries

The MIT license text above also covers `docx`, `pdf-lib`, `@pdf-lib/fontkit`, `exceljs`, `KaTeX`, `jsPDF`, and `jsPDF-AutoTable`. Their copyright notices and complete license texts are in the linked upstream `LICENSE` files. `docx-preview` and `pdfjs-dist` use the Apache License 2.0; `import-linter` uses the BSD 2-Clause license.
