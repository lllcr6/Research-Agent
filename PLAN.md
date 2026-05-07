# Paper Research Agent Plan

## Goal
Build a Triton-backed paper research agent that can:

- search arXiv for relevant papers,
- filter results by topic, number of papers, publication year, and recency,
- write selected papers to a bibliography file in BibTeX format,
- optionally download matching PDFs,
- explain failures clearly when a PDF download does not work,
- and support multi-turn interactions with the user.

The implementation uses the OpenAI Agents SDK with an OpenAI-compatible Triton
client. The code is split across the `paper_research/` package, with
`paper_research_agent.py` kept only as a thin launcher.

## Implementation Status

### Completed

- Triton client setup and model configuration.
- OpenAI Agents SDK integration for tool calling and turn management.
- Modular package layout instead of a single monolithic file.
- arXiv retrieval and result normalization.
- Deterministic filtering by keywords, categories, year, and recency.
- BibTeX generation with duplicate detection and update/append behavior.
- Optional PDF download with per-paper success/failure reporting.
- Explicit session management with unique `session_id` values.
- Conversation state persisted under `./agent_sessions/` with opt-in resume via
  `--session_id`.
- Interactive startup now prints the active `session_id`.
- Interactive and one-shot CLI entry points.

### Still To Do

- Scenario-based evaluation suite.
- Pass@k or similar metrics for evaluation runs.
- Run artifact capture for evaluation debugging.
- Comparison harness across model, instruction, and tool variants.

## Architecture

### 1. Triton-backed model client

- Reuse the Triton API pattern from `tritonai_example.py`.
- Keep model selection configurable so the same agent can be run with different
  Triton models.

### 2. Agent layer

- Use a system prompt that emphasizes:
  - asking clarifying questions when the request is underspecified,
  - never fabricating metadata,
  - respecting filter constraints exactly when possible,
  - and recording what was selected and why.
- Expose tools for:
  - arXiv search,
  - paper selection,
  - bibliography path management,
  - bibliography writing,
  - PDF download,
  - and session inspection/reset.
- Preserve conversation state within a session so follow-up turns can refine
  the search, expand or narrow the result set, or append to an existing
  bibliography.
- Make session boundaries explicit so a new interactive run starts cleanly by
  default, while existing state is only reused when the user passes
  `--session_id`.

### 3. arXiv retrieval pipeline

- Query arXiv through its public API.
- Normalize each result into a consistent internal paper record.
- Support filters for:
  - topic keywords,
  - requested number of papers,
  - publication year range,
  - recency windows such as "last N years" or "most recent".
- Rank or slice results after filtering while keeping the logic deterministic.
- Avoid duplicates by checking arXiv ID first.

### 4. Bibliography handling

- Write output in BibTeX by default.
- Include only metadata that is actually available:
  - title,
  - authors,
  - year,
  - arXiv ID,
  - URL,
  - abstract,
  - categories when present.
- If some fields are missing, omit them rather than inventing placeholders.
- Support updating an existing bibliography file instead of overwriting it
  blindly.
- When appending, preserve existing entries and skip duplicates.

### 5. PDF download behavior

- Attempt to download the PDF for each selected paper when requested or when
  enabled by default.
- Store PDFs in a predictable local directory tied to the bibliography run.
- Record a per-paper download status with a clear failure reason, such as:
  - no PDF URL available,
  - network error,
  - timeout,
  - HTTP error,
  - or filesystem write failure.
- Make sure failed downloads do not block the bibliography write.

### 6. Multi-turn interaction

- Maintain a lightweight conversation state object with:
  - the current search constraints,
  - already-selected papers,
  - bibliography target path,
  - and whether PDF download is enabled.
- Allow follow-up prompts like "add two more papers from 2024" or "replace the
  previous results with only theory papers".
- Make the agent ask for missing essentials only when needed, such as a
  destination bibliography path.
- Treat session persistence as opt-in via an explicit session identifier rather
  than an implicit carry-over from previous interactive runs.

## Evaluation Plan

Evaluation is intentionally left for future work.

### 1. Scenario-based test suite

Create a deterministic scenario suite focused mainly on single-turn behavior.

### 2. Metrics

Report pass@k or a similar metric per scenario rather than one blended score.

### 3. Logs and inspection

Persist run artifacts so previous executions can be inspected later.

### 4. Comparisons across versions

Support running the same scenario set against different agent variants.

### 5. Manual multi-turn check

Add a small interactive or replayable harness for manual multi-turn evaluation.

## Implementation Phases

1. Inspect the Triton example and choose the agent framework integration point.
2. Implement the arXiv search and normalization layer.
3. Implement bibliography parsing, deduplication, and BibTeX writing.
4. Add optional PDF download and failure logging.
5. Wire everything into a multi-turn agent with tool calls.
6. Build the scenario-based evaluation suite and log capture.
7. Add comparison support for model/instruction/tool variants.
8. Run tests, inspect logs, and tighten behavior before finalizing.

## Acceptance Criteria

- The agent can search arXiv, filter by the requested constraints, and return a
  sensible set of papers.
- Bibliography output is valid BibTeX and never fabricates unavailable metadata.
- Duplicate papers are skipped when updating an existing bibliography file.
- PDF downloads are attempted when requested, and failures produce a readable
  reason.
- The implementation supports multi-turn refinement of the search without
  losing prior context.
- A new interactive run starts in a fresh session unless `--session_id` is
  provided, and the active session ID is shown to the user.
- Evaluation artifacts, metrics, and comparisons remain to be implemented.

## Notes

- `paper_research/` contains the implementation modules.
- `paper_research_agent.py` is only the command-line entry point.
- `requirements.txt` lists the runtime dependencies.
