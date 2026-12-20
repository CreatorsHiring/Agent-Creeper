# Execution and evidence

## Retrieval boundary

Each semaphore slot runs an independent StateGraph with a mutable Company result. One browser is shared. Every domain gets a new context, and every page closes in a finally block. Main requests use Python HTTP connections pinned to a validated public DNS answer while retaining the original TLS hostname. Each redirect is checked again. The browser receives the response through Playwright routing. Subresources also pass through the transport. Service workers, sockets, images, stylesheets, fonts and media are blocked. A network egress policy is advisable for deployment with untrusted inputs.

Robots rules are cached by origin. The transport spaces requests using crawl delay and request rate, rejects unavailable policies except missing files, and stops an origin on HTTP 429. Python RobotFileParser has limited wildcard handling. The 8 MB response cap applies before browser decoding. Background thread operations already in progress can outlive an asyncio timeout until their socket timeout.

BeautifulSoup resolves anchors against the final URL. A min heap uses negative priorities for company and leadership (10), contact (9), press (8), pricing (7), products (6), docs (5), careers (3) and blog (2). Visited targets and depth limit expansion. A used category gets an eleven-point penalty. The homepage counts toward the budget.

## Evidence and research

Metadata, role addresses and profile context are collected before boilerplate removal. Trafilatura produces Markdown with a text fallback. Relevant lines go first. The context builder charges roughly one token per three UTF-8 bytes including source headers. This estimates evidence size only. System messages, output schema and provider tokenization affect actual usage.

The model receives untrusted text and returns claims with quotes. Source URLs and normalized quotes must match evidence. Names and roles must occur in their quotes. Inferred audience segments are flagged. Email purposes derive from mailbox names. A plan selects an index from deterministic queries for missing fields. Queries are deduplicated. Empty results allow another strategy while budget remains. Search snippets are evidence, and ranking adds no points.

Identity scoring weights owner evidence 25%, affiliation 30%, compatible role 20%, current professional evidence 10%, independent URL corroboration or direct association 10% and URL consistency 5%. Headline evidence can be stale. This verifies the identity association, not continued employment. Direct named official links take priority. Otherwise require a unique winner at 0.85 or above, with at least IDENTITY_MARGIN (default 0.08) between eligible peers. The model can interpret exact supplied lines but cannot assign the score. A search hit alone adds no points.

The per-domain allowance is the smaller of MAX_SEARCH_REQUESTS and three base attempts plus one per unresolved company field and three per known leader. It is recalculated after validation. Named lookups precede quoted variants, reverse URL lookups and biography queries. Reverse searches inspect a bounded excerpt around the profile URL. Only pages associating the same slug, owner, company and compatible role can contribute independent corroboration. RapidFuzz ranks slug similarity for follow-up queries.

Confidence sums binary supported overview, audience, contacts and leadership components, the verified fraction of leadership, and the official fraction of unique supporting URLs using README weights. This source-quality proxy does not independently adjudicate every contradiction. Both scores are engineering heuristics, not calibrated probabilities.

## Persistence

Workers return indexed records. One consumer orders completed records, validates the whole batch, writes a sibling temporary file and calls os.replace. Intermediate checkpoints count only finished statuses while total_domains remains the requested size. Separate CLI processes should use separate output paths. Error records avoid raw exception strings to protect secrets.

### Leadership search and verification

Before searching, the resolver checks named profile links from rendered company pages. When research is needed and there is no founder, a founder question runs first. Named founder profile searches precede other unresolved people, with a broader founder account query as a fallback within the configured budget. Profile-only queries skip full extraction. Unresolved candidates with company evidence can receive structured semantic review.

Tavily sometimes returns a URL as the title. The resolver reads the profile owner from the heading, excludes activity posts and checks the headline or present experience against the known company and role. Common corporate suffixes are removed for comparison. A surname initial needs both an exact full-name slug and a present experience entry. Profiles with equally plausible matches remain ambiguous. A verified match reflects the available public evidence at search time. Search snippets can lag employment changes.
