# Batch JSON guide

[Generated JSON Schema](schema.json) gives exact types and defaults. The writer validates every checkpoint with Batch.

| Field | Type and meaning |
|---|---|
| metadata | Object with integer total_domains, successful, partial and failed, string llm_provider and llm_model, numeric total_execution_time_seconds and boolean illustrative |
| companies | Ordered array of Company objects |
| domain, company_name | Normalized string domain (invalid for rejected syntax), nullable display name |
| company_headquarters | Nullable location string. Official evidence takes priority, then Tavily results. |
| status | success for complete core fields, partial for some usable data, failed when none of the four intelligence categories is populated |
| company_overview | Nullable two-sentence string |
| target_audience | Array of objects with audience (string) and evidence_type (explicit or inferred). Explicit segments are directly stated. Inferred segments are interpretations of the cited evidence. |
| source_urls | Field-level citations for company_name, company_headquarters and company_overview (nullable strings). target_audience maps each exact audience label to its source URL. Older records without a recorded company name citation retain null. |
| contact_points | Array of objects with email, purpose and source_url strings |
| leadership | Array containing name, role, source_url, nullable linkedin_url, and linkedin_verification |
| linkedin_verification | Object containing verified, ambiguous, unverified or not_found status, nullable identity_match_score from zero to one and source_urls array |
| data_confidence_score | Number from zero to one |
| sources, missing_fields | Arrays of URLs and field names. Missing LinkedIn is optional for success |
| metrics | Integer pages_attempted, pages_crawled, search_queries, llm_calls, raw_html_bytes and cleaned_text_bytes. Nullable integer input_tokens and output_tokens. Nullable numeric estimated_cost_usd and estimated_context_reduction. Numeric execution_time_seconds and string array models_used |
| errors | Array of stage, error_type, message strings and nullable url |

Token and cost sums cover reported calls only. Unknown totals start as null. Estimated USD uses LiteLLM pricing and excludes Tavily charges and free-tier credits. Context reduction compares estimated selected website text against rendered HTML. Empty arrays and nulls preserve a common record shape.
