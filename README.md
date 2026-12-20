# Agent Creeper

Agent Creeper is a Python CLI that researches public company websites and writes a source-linked JSON report. Give it one or more domains to collect headquarters, product summaries, target audiences, business contacts and leadership profiles.

## Quick start

Install [Git](https://git-scm.com/downloads) and [uv](https://docs.astral.sh/uv/getting-started/installation/). Run the following commands from the directory where you keep your projects.

```sh
git clone https://github.com/CreatorsHiring/Agent-Creeper.git
cd Agent-Creeper
uv python install 3.14.8
uv sync --locked
uv run playwright install chromium
```

The project pins Python 3.14.8. `uv sync --locked` creates the local virtual environment and installs the application and development dependencies from [uv.lock](uv.lock). On Linux machines missing browser libraries, use `uv run playwright install --with-deps chromium` for the browser installation.

### Configure credentials

Copy [.env.example](.env.example) to `.env` once. Choose the command for your shell.

| Shell | Command |
|---|---|
| PowerShell | `Copy-Item .env.example .env` |
| macOS or Linux | `cp .env.example .env` |

Open `.env` and set `GEMINI_API_KEY` for structured extraction and `TAVILY_API_KEY` for web research. Keep this file private. Live runs send selected public website text to the model and may send company names, professional identities and profile URLs to Tavily. Both services may incur charges.

### Run the CLI

```sh
uv run agent-creeper --domains postman.com
```

Watch the terminal for crawl progress, extraction, searches and saved checkpoints. The last output line gives the absolute path to the report. By default, each run creates a new file named `output/company_data_YYYYMMDD_HHMMSS.json` using local time. Runs started in the same second get a numeric suffix.

| Task | Command |
|---|---|
| Run the assessment batch | `uv run agent-creeper --domains postman.com supabase.com vapi.ai` |
| Read a JSON array of domains | `uv run agent-creeper --input examples/domains.json` |
| Specify a destination | `uv run agent-creeper --domains postman.com --output output/postman.json` |
| Limit crawling and disable Tavily | `uv run agent-creeper --domains example.org --max-pages 3 --max-searches 0` |
| Inspect available options | `uv run agent-creeper --help` |

An explicit `--output` or configured `OUTPUT_FILE` can overwrite an existing file. Without API keys, you can still run the browser and deterministic extractors, but expect incomplete records. For a quota-free check of the installation, run `uv run pytest`.

## Technology and dependencies

[pyproject.toml](pyproject.toml) declares the dependencies and registers `agent-creeper` as the entry point for [cli.py](src/agent_creeper/cli.py). The application uses the following components.

| Component | Purpose | Implementation |
|---|---|---|
| Python 3.14.8 | Runs the CLI. Standard library modules handle arguments, concurrency, priority queues, logging and file operations. | [CLI](src/agent_creeper/cli.py), [batch processor](src/agent_creeper/services/batch_processor.py) |
| uv and uv_build | Manage the Python environment, lock dependencies and build the package. | [Project configuration](pyproject.toml), [lockfile](uv.lock) |
| python-dotenv | Loads local settings and credentials before configuration validation. | [config.py](src/agent_creeper/config.py) |
| LangGraph | Runs an independent stateful workflow per domain and routes unresolved questions back through research. | [workflow.py](src/agent_creeper/agent/workflow.py), [router.py](src/agent_creeper/agent/router.py) |
| Playwright and Chromium | Render JavaScript in isolated browser contexts and return the resulting HTML. | [browser.py](src/agent_creeper/tools/browser.py) |
| Tenacity | Retries selected transient navigation failures with bounded exponential backoff. | [browser.py](src/agent_creeper/tools/browser.py) |
| PySocks | Provides SOCKS compatibility for networking dependencies. The default crawl requires no proxy. | [Dependency declaration](pyproject.toml) |
| BeautifulSoup4 | Parses anchors, metadata, mail links, image captions and the text associated with profile links. | [link_discovery.py](src/agent_creeper/tools/link_discovery.py), [preprocessor.py](src/agent_creeper/tools/preprocessor.py) |
| Trafilatura | Extracts the main page content as Markdown for the evidence pipeline. | [preprocessor.py](src/agent_creeper/tools/preprocessor.py) |
| LiteLLM | Provides asynchronous model calls, checks structured output support and exposes usage and pricing information. | [client.py](src/agent_creeper/llm/client.py), [metrics.py](src/agent_creeper/utils/metrics.py) |
| Gemini Flash | Default model for interpreting evidence, selecting between search options and reviewing uncertain identities. | [prompts.py](src/agent_creeper/llm/prompts.py), [identity_review.py](src/agent_creeper/services/identity_review.py) |
| Pydantic v2 | Validates configuration, model responses, company records and complete JSON batches. | [schemas.py](src/agent_creeper/schemas.py) |
| Tavily Python SDK | Searches for missing facts and candidate profiles, then returns evidence for another validation pass. | [search.py](src/agent_creeper/tools/search.py) |
| RapidFuzz | Compares normalized names with profile URL slugs to prioritize follow-up searches. | [entity_resolver.py](src/agent_creeper/services/entity_resolver.py) |
| pytest and pytest-asyncio | Exercise synchronous and asynchronous code using fixtures, mocked services and real Chromium. | [Tests](tests/) |
| Ruff | Checks formatting, imports and lint rules locally and in CI. | [Tool settings](pyproject.toml), [CI workflow](.github/workflows/ci.yml) |

### Why LiteLLM?

The extraction, planning and identity review code all call the same `LLMService.generate()` method. Each caller supplies its prompt, evidence and expected response schema. The service handles provider credentials, timeouts, retries, model selection and token accounting in one place.

For structured calls, the service checks model support, passes the Pydantic schema through `response_format` to `litellm.acompletion()`, then validates the returned JSON. Unsupported schema modes are rejected. This keeps the research workflow independent of Gemini-specific SDK calls and avoids a separate proxy server.

The default model is `gemini/gemini-3.1-flash-lite`. To try another compatible model, set `LLM_MODEL` or pass `--model provider/model` and supply that provider's credentials. `FALLBACK_MODEL` is optional.

## LangGraph workflow

The [batch processor](src/agent_creeper/services/batch_processor.py) shares Chromium and the Tavily client across the batch. An `asyncio.Semaphore` limits concurrent companies. Each company gets its own browser context, model call counters and compiled `StateGraph`.

```mermaid
flowchart TD
    start([START]) --> crawl["crawl · Render and rank pages"]
    crawl --> preprocess["preprocess · Build evidence"]
    preprocess --> extract["extract · Collect supported claims"]
    extract --> entity_resolution["entity_resolution · Verify profiles"]
    entity_resolution --> validate["validate · Identify gaps"]
    validate -->|Research needed and budget available| search_planning["search_planning · Select a query"]
    validate -->|Complete or research unavailable| finalize["finalize · Set status and score"]
    search_planning -->|Unused query| search["search · Query Tavily"]
    search_planning -->|No remaining query| finalize
    search -->|Merge evidence and reassess| extract
    search -->|Search error| finalize
    finalize --> finish([END])
```

[workflow.py](src/agent_creeper/agent/workflow.py) connects the eight nodes. [nodes.py](src/agent_creeper/agent/nodes.py) implements their actions. [AgentState](src/agent_creeper/agent/state.py) carries discovered and visited URLs, evidence, attempted queries, unresolved people and the evolving company record.

The key decision happens after validation. The [router](src/agent_creeper/agent/router.py) checks missing fields, signs of an incomplete founding team, search availability and remaining budget. A successful search returns to extraction with the existing evidence. The browser does not need to repeat the original crawl.

## End-to-end example with `postman.com`

### 1. Start with the official website

The CLI validates the arguments and settings, then the batch processor starts a workflow for `postman.com`. The [URL utilities](src/agent_creeper/utils/url_utils.py) normalize the domain and reject unsafe destinations. The browser manager checks robots rules and validates redirect targets. Python fetches responses through a connection pinned to a validated public address. Playwright supplies those responses to Chromium, waits for visible body text and captures the rendered HTML.

### 2. Discover and rank links

BeautifulSoup reads each anchor's destination and visible text. The [crawler](src/agent_creeper/tools/crawler.py) resolves relative links, removes duplicates and puts relevant links from the company domain and its subdomains into a priority queue.

In the recorded run, the crawler reached `/company/about-postman/` and `/company/press-media/`. These routes came from website links. The ranking rules give company and leadership pages a priority of 10, contact pages 9, press pages 8 and pricing pages 7. Once a category has been visited, the crawler lowers the priority of similar pages to improve coverage.

### 3. Prepare evidence before calling LiteLLM

The [preprocessor](src/agent_creeper/tools/preprocessor.py) performs four operations before the extraction request.

1. **Preserve details that cleanup could remove.** Collect titles, descriptions, business mailboxes, headquarters statements, leadership captions and named LinkedIn links. A footer may contain the only public contact address.
2. **Clean the document.** Remove scripts, styles, navigation and cookie banners. Trafilatura extracts Markdown. BeautifulSoup supplies fallback text when the main extraction is too short.
3. **Keep provenance.** Store the cleaned text, final URL, title, retrieval status, contact information and estimated token count in an `Evidence` record.
4. **Build the model context.** Prioritize relevant lines, remove repeated text across pages and label each selected block with its source URL. The default limits are 2,500 estimated tokens per page and 12,000 per extraction.

The recorded Postman crawl produced 2,776,244 bytes of rendered HTML and 35,635 bytes of cleaned text. Gemini reported 6,705 input tokens for the extraction call. The context builder estimates tokens from UTF-8 byte length, while the usage metrics come from the provider.

### 4. Extract and check company facts

Python collects published role-based email addresses and looks for explicit headquarters statements. The [extractor](src/agent_creeper/services/extractor.py) sends selected evidence to Gemini through LiteLLM. The [system prompt](src/agent_creeper/llm/prompts.py) treats page content as untrusted, requests supporting quotations and distinguishes stated audiences from inferred ones.

Pydantic checks the response structure. The extractor then checks source URLs and quotations against the collected evidence. A labelled founder caption can supply additional names when a paragraph discusses only one executive.

### 5. Use Tavily to resolve gaps

The [validator](src/agent_creeper/services/validator.py) identifies missing information. If the company website has already supplied sufficient evidence, the graph can finish without a Tavily request. Otherwise the planner selects an unused query for a specific gap.

| Gap | Example research action |
|---|---|
| Headquarters unclear | Search the official domain for a headquarters statement, then broaden the query if needed and budget permits. |
| Only one co-founder identified | Search for the founding team and compare the returned names with the existing roster. |
| Leader identified without a profile | Search for a name, company and role, for example `site:linkedin.com/in/ Abhinav Asthana Postman CEO`. |
| Multiple plausible profiles | Try quoted names or look for biographies that explicitly link a candidate URL to the person and company. |

Tavily returns up to five results per request. The search adapter normalizes URLs, combines titles and snippets, and converts them into the same evidence format as website pages. Selected reverse searches also inspect an excerpt around a profile link. The graph deduplicates results before the next pass.

### 6. Verify identities and write the report

The resolver checks profile ownership, employer, role, current professional evidence, corroborating links and URL consistency. A named company biography has priority. For uncertain candidates, Gemini can compare professional evidence using a separate schema. Python checks the returned quotations and calculates the score. Profile searches skip the general company extraction call, which is how the Postman run could use three searches with only one model call.

A candidate normally needs a score of at least 0.85 and a lead of 0.08 over an eligible peer. Unresolved profiles keep a null URL. A URL in `sources` means the agent encountered it. The accepted profile and supporting evidence appear under `leadership[].linkedin_url` and `linkedin_verification`.

The [JSON writer](src/agent_creeper/utils/json_writer.py) validates the batch, writes a temporary file and atomically replaces the checkpoint after each company finishes. A single writer preserves input order even when companies finish out of order.

## Recorded assessment

One local run on 20 December 2026 processed the three domains in [examples/domains.json](examples/domains.json) in 72.61 seconds using Gemini Flash Lite. The table describes that execution. Website content, search results and model responses can change between runs.

| Domain | Pages retrieved | Tavily requests | Model calls | Profiles accepted / leaders extracted |
|---|---:|---:|---:|---:|
| postman.com | 8 | 3 | 1 | 3 / 3 |
| supabase.com | 8 | 5 | 2 | 2 / 2 |
| vapi.ai | 8 | 5 | 3 | 1 / 1 |

The denominator counts people extracted in this run. It does not establish that the agent discovered every leader or independently proved ownership of every account.

## Reading and tuning results

Start with the batch `metadata`, then review each company's `status`, `missing_fields`, `source_urls`, `errors` and `metrics`. A record can be successful while headquarters or some LinkedIn profiles remain unresolved. See the [field guide](docs/output_schema.md), [JSON Schema](docs/schema.json) and [illustrative record](examples/sample_output.json).

The [company confidence score](src/agent_creeper/services/confidence.py) weights overview evidence at 25%, audience at 20%, contacts at 15%, leadership at 20%, verified profile coverage at 10% and official source coverage at 10%. Both company and identity scores are heuristics. Model costs use estimated list prices and exclude search charges and free-tier adjustments.

CLI flags take precedence over environment variables, followed by `.env` and the [configuration defaults](src/agent_creeper/config.py).

| Setting | Default | Scope |
|---|---:|---|
| `MAX_CONCURRENT_DOMAINS` | 2 | Active companies per batch |
| `MAX_PAGES_PER_DOMAIN` / `MAX_CRAWL_DEPTH` | 8 / 2 | Page attempts and link depth per company |
| `MAX_SEARCH_REQUESTS` / `MAX_LLM_CALLS` | 10 / 8 | Search and model attempt ceilings per company, including retries |
| `REQUEST_TIMEOUT_MS` / `DOMAIN_TIMEOUT_SECONDS` | 30000 / 180 | Request and company time limits |
| `MAX_TOKENS_PER_PAGE` / `MAX_CONTEXT_TOKENS` | 2500 / 12000 | Estimated evidence limits |
| `IDENTITY_THRESHOLD` / `IDENTITY_MARGIN` | 0.85 / 0.08 | Profile acceptance and separation |
| `SAVE_RESEARCH_TRACE` | false | Save queries, candidate evidence and decisions under `output/traces/<batch stem>/<input position>.json` |

Use `--log-level DEBUG` for page-level progress. Keep optional traces private because they contain professional profile data. Public pages can block automated requests, and search snippets may be incomplete or stale. The agent does not sign in or bypass CAPTCHAs. Review important claims at their cited sources.

## Tests and continuous integration

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

The default tests use local fixtures, mocked provider responses and real Chromium. The [GitHub Actions workflow](.github/workflows/ci.yml) runs these checks without API keys. To run the live assessment, configure both keys, set `RUN_LIVE=1` in your shell and run `uv run pytest tests/test_live.py`. The live test consumes provider quota and writes a report.

For more detail, see the [architecture notes](docs/architecture.md) and [development record](docs/phases.md).
