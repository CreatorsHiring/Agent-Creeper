# Agent Creeper

Company websites spread product descriptions, customer examples, biographies and contacts across different routes. Agent Creeper discovers those routes and produces one source-linked JSON batch for public company research. It runs locally as a packaged Python CLI.

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) on a machine supported by Playwright. On Windows, use PowerShell.

```powershell
winget install --id astral-sh.uv -e
uv python install 3.14.8
uv sync --locked
uv run playwright install chromium
Copy-Item .env.example .env
```

On Linux, install Chromium system packages with `uv run playwright install --with-deps chromium`. Copy the example with `cp .env.example .env`. Keep .env private. Set GEMINI_API_KEY for extraction and TAVILY_API_KEY for conditional search. Missing keys disable those capabilities. Without either, the crawler can still return published role mailboxes. The CLI sends selected public text to the configured model and may send domains and professional identities to Tavily. Live calls may incur charges.

[.env.example](.env.example) lists settings. CLI overrides environment variables, which take precedence over .env. LLM_MODEL defaults to gemini/gemini-3.1-flash-lite. FALLBACK_MODEL accepts a LiteLLM provider/model with credentials in that provider's environment variables. Unsupported schema modes are rejected. The local LiteLLM catalog reported schema support for the default. Account access remains untested.

## Usage

```sh
uv run agent-creeper --domains postman.com supabase.com vapi.ai
uv run agent-creeper --input examples/domains.json
uv run agent-creeper --domains postman.com --output output/postman.json
uv run agent-creeper --domains supabase.com --model gemini/gemini-3.1-flash-lite
uv run agent-creeper --domains example.org --max-pages 3 --max-searches 0 --log-level DEBUG
```

Each run creates one file under `output/company_data_YYYYMMDD_HHMMSS.json` using local start time. Same-second collisions add `_1`, `_2`, and so on. All checkpoints for the run share that file. An explicit `--output` or active `OUTPUT_FILE` selects a fixed path and can overwrite it. Open the printed path. Inspect metadata counts, then each company's status, evidence URLs, missing_fields and errors. A completed batch can include failed records. [Field guide](docs/output_schema.md) · [Illustrative failed record](examples/sample_output.json)

## Architecture

```mermaid
flowchart TD
  A[CLI and validated settings] --> B[Async batch with shared Chromium]
  B --> C[Isolated company graph]
  C --> D[Rank links and render pages]
  D --> E[Clean and budget evidence]
  E --> F[Extract structured claims]
  F --> G[Verify identities and validate fields]
  G -->|Gaps and budget| H[Plan search]
  H -->|New query| I[Tavily]
  I -->|New evidence| F
  H -->|No query| J[Score and finalize]
  I -->|No progress| J
  G -->|Complete or limited| J
  J --> K[Ordered atomic JSON checkpoint]
```

Under src/agent_creeper, agent/ owns LangGraph routing, tools/ owns Playwright, BeautifulSoup, Trafilatura and Tavily, llm/ wraps LiteLLM, services/ handles evidence checks, RapidFuzz and batch coordination, and utils/ handles URL safety, metrics and persistence. Pydantic v2 defines the contracts in schemas.py. Config uses python-dotenv. Tests, fixtures, examples and docs live at the repository root.

The crawler prioritizes discovered links and defers repeated categories. Only unresolved fields trigger research. A direct biography link can resolve an identity. Competing credible profiles stay null. Confidence weights overview, audience, contacts, leadership, verified profiles and official sources at 25/20/15/20/10/10 percent. See [architecture](docs/architecture.md) for the rules.

Defaults allow two concurrent domains, 180 seconds each, eight page attempts, depth two, up to ten searches and eight model attempts per company. Tenacity bounds transient navigation retries. Evidence is deduplicated and budgeted at 2,500 estimated tokens per page and 12,000 per extraction. Provider usage and estimated list prices are separate from actual charges.

## Verification

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Offline tests use local HTML and mocked network/provider responses with real Chromium. CI installs its browser separately. To run the paid assessment after configuring both credentials, set RUN_LIVE=1 and run `uv run pytest tests/test_live.py`. This writes the configured output file.

### Observed assessment crawl

On 2026-12-20, running the following command without credentials produced three validated records in 11.99 seconds with no search or model calls.

```sh
uv run agent-creeper --input examples/domains.json --max-pages 2 --max-searches 0 --output output/crawl_smoke.json
```

| Domain | Pages retrieved | Business contacts | Status |
|---|---:|---:|---|
| postman.com | 2 | 1 | partial |
| supabase.com | 2 | 0 | failed |
| vapi.ai | 2 | 1 | partial |

The Supabase failure above describes missing intelligence despite successful navigation in the keyless smoke test.

### Credentialed assessment

The full rerun used Gemini and Tavily and took 73.25 seconds. After revalidating the saved records with the official role-attribution fallback for Postman's name, all three met the core success criteria. Each domain returned eight pages. The run used 15 model calls and seven searches. No LinkedIn URL passed verification. Supabase leadership was limited to its general counsel. These observations describe one batch and exclude the earlier diagnostic run.

## Limits and next improvements

Public GET requests, resource filtering and short render waits can miss content loaded late or behind interactive controls. No login, CAPTCHA handling or access bypass is provided. Conservative email and identity filters reduce recall. Quotes establish provenance but cannot guarantee semantic entailment. Review conflicts before business use. Next steps include provider-specific token calibration, evaluation against hand-checked biographies and broader robots policy fixtures. [Development and test record](docs/phases.md)


### Inspect identity decisions

Set SAVE_RESEARCH_TRACE=true in .env to record query history, result titles and URLs, candidate evidence, score components and rejection reasons under output/traces/<batch stem>/<input position>.json. Traces are off by default and contain public professional information. Keep them private. The JSON result excludes trace data. Use --max-searches to set a smaller ceiling. The agent may spend fewer calls as evidence becomes complete.
