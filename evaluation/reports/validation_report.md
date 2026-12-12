# VaultRAG Gold Eval – Validation Report

## Corpus inspection
- Structure: flat JSON list of 75 objects; fields: source, document_id, chunk_id, chunk_count, access_level, page_content (all present on every record)
- 20 unique documents / 20 unique sources (1:1 source↔document_id), 75 chunks
- Chunk IDs are 0-based and contiguous in every document; chunk_count matches actual chunks for all 20 docs
- Duplicate chunk texts: 0. Source-path anomalies: 0. Missing metadata: 0
- Departments: Finance (5 docs/20 chunks), HR (5/19), Sales (5/19), Operations (5/17)
- Access: HR = `hr` (19 chunks); all Finance/Sales/Operations = `public` (56 chunks). No `admin`-level docs exist.

## Dataset checks (all pass)
Exactly 30 queries; unique IDs; non-empty answers; every chunk ref exists and source/document_id/chunk_id/access_level match the JSON;
HR 7 / Finance 7 / Sales 7 / Operations 7 / Cross-document 2; no public query cites HR chunks; HR queries use role `hr`;
both cross-doc queries cite 2 distinct documents; every key number/phrase in each answer was string-matched in its cited chunk(s).

## Counts
- 30 queries; 35 relevant-chunk references (25 queries with 1 chunk, 5 with 2); 33 unique chunks referenced of 75; all 20 documents covered
- Roles: 23 public, 7 hr

## Manual-review flags
1. HR_003 – maternity text is internally ambiguous: "26 weeks for the first two surviving children" vs "12 weeks for employees with two or more surviving children" (overlap at the 2nd child). Question targets the first child only.
2. SAL_001 and SAL_006 – the same fact appears in two documents (discount policy + sales playbook; pipeline review + playbook). Both chunks are labelled relevant. Drop one if you want strict single-gold labels.
3. HR_006 – needs two chunks of one document (probation length in chunk 0, extension limit in chunk 2).
4. XDOC_001 – bookings and recognized revenue are different measures (the corpus says so); the answer compares performance vs target/plan, not like-for-like values.
5. Corpus limits: no `admin`-only docs, so no admin-role queries; Finance/Sales/Ops are all public, so access-control tests are HR-vs-public only; many chunks are short, so single-chunk labels are the norm.
