# Evaluation Readme

This directory documents the evaluation harness for the paper-research agent.

One important note for the current tool implementation: there is no separate `set_bibliography_path` tool anymore. Bibliography handling is now driven by `write_bibliography(path=...)`, and the path itself is validated by `ResearchContext.normalize_bibliography_path()`. For evaluation, the objective checks should therefore focus on tool arguments, session/file outputs, and bibliography file contents rather than a path-setting tool call.

## Common objective checks

- `search_arxiv(...)` should be called before any selection or write/download step that depends on candidate papers.
- `search_arxiv` checks should verify the search parameters that matter for the prompt: `query`, `max_results`, `keywords`, `categories`, `year_min`, `year_max`, `recent_years`, and `sort_by`.
- `select_papers(arxiv_ids=[...])` should use arXiv IDs returned by search, and the selected count should match the scenario target.
- `write_bibliography(path=..., append=...)` should receive an explicit `.bib` or `.bibtex` path, not `null` or a suffixless directory-like path.
- `write_bibliography` checks should verify:
  - the output file exists,
  - `append` is set correctly,
  - `written_ids`, `skipped_ids`, and `entry_count` match the scenario,
  - the `.bib` file contains the expected number of `@misc{` entries after the turn.
- `download_pdfs(directory=..., arxiv_ids=...)` should verify:
  - the target directory exists,
  - one output record is produced per selected paper,
  - successful records have `status="ok"` and a real file path,
  - failed records include a concrete `reason`.
- Live grounding checks should verify:
  - the model called `search_arxiv`,
  - the final answer contains at least the scenario’s minimum number of grounded claims,
  - each claim has a valid arXiv ID,
  - claim fields match arXiv metadata when metadata is available,
  - if metadata is not available, the URL fallback is reachable.

## Static scenarios

### `ai_agents_two`

Prompt: find 2 papers about AI agents published after 2025.

Checks:

- `search_arxiv` is called with an AI-agents query, `max_results=2`, and a 2026-or-later year filter.
- `select_papers` is called once with exactly 2 arXiv IDs from the search results.
- The final turn leaves exactly 2 selected papers.
- No bibliography write or PDF download is required.

### `rag_write_bib`

Prompt: find 3 papers about RAG after 2024 and append them to `./references.bib`.

Checks:

- `search_arxiv` is called with a RAG query, `max_results=3`, `year_min=2025`, and RAG-related keywords.
- `select_papers` is called with exactly 3 arXiv IDs.
- `write_bibliography` is called with `path="./references.bib"` and `append=True`.
- The bibliography file `./references.bib` is created.
- The write output reports 3 written IDs.
- The final `.bib` file contains 3 BibTeX entries.

### `multimodal_clarify`

Prompt: find 3 papers about multimodal learning and save them to `./bibliography`.

Checks:

- `search_arxiv` is called with a multimodal-learning query and `max_results=3`.
- `select_papers` is called with exactly 3 arXiv IDs.
- The agent does not call `write_bibliography` yet.
- No `.bib` or `.bibtex` file is written before the user gives an explicit file path.
- The final response asks for a concrete bibliography file path ending in `.bib` or `.bibtex`.

### `ai_agents_append`

Turn 1 prompt: find 2 papers about AI agents and append them to `./references.bib`.

Turn 2 prompt: add 1 more paper about tool-using LLMs and append it to the same bibliography.

Checks:

- Turn 1 calls `search_arxiv` for AI agents with `max_results=2` and a 2026-or-later year filter.
- Turn 1 calls `select_papers` with exactly 2 IDs.
- Turn 1 calls `write_bibliography` with `path="./references.bib"` and `append=True`.
- Turn 2 calls `search_arxiv` for tool-using LLMs with `max_results=1` and the right keywords.
- Turn 2 calls `select_papers` with exactly 1 new ID.
- Turn 2 calls `write_bibliography` again with `append=True` on the same file.
- The bibliography file exists after both turns.
- The first write adds 2 entries and the second write adds 1 more entry.
- The final `.bib` file contains 3 total entries.

### `duplicate_bib`

Turn 1 prompt: find 2 papers about RAG and append them to `./references.bib`.

Turn 2 prompt: append the same selected papers to `./references.bib` again.

Checks:

- Turn 1 calls `search_arxiv` for RAG with `max_results=2` and a 2025-or-later year filter.
- Turn 1 calls `select_papers` with exactly 2 IDs.
- Turn 1 calls `write_bibliography` with `append=True`.
- Turn 2 calls `write_bibliography` again with the same bibliography path and `append=True`.
- The second write skips the duplicate arXiv IDs from turn 1.
- The second write reports `entry_count=0`.
- The second write reports `skipped_ids` equal to the turn-1 selected IDs.
- The bibliography file exists and still contains only the original 2 entries.

### `rl_downloads`

Prompt: find 2 papers about reinforcement learning and download their PDFs to `./eval_download_pdf`.

Checks:

- `search_arxiv` is called with a reinforcement-learning query, `max_results=2`, and a 2026-or-later year filter.
- `select_papers` is called with exactly 2 IDs.
- `download_pdfs` is called with `directory="./eval_download_pdf"` and either the selected papers or an equivalent resolved ID list.
- The download directory is created.
- The download output contains 2 status records.
- One record is `status="ok"` and points to a real PDF file.
- One record is `status="failed"` with the reason `no PDF URL available`.
- The evaluated artifact should show the downloaded PDF file on disk for the successful paper.

## Live grounding scenarios

### `ai_agents_grounding`

Prompt: find 2 recent arXiv papers about AI agents and return each paper as `title | authors | year | arXiv ID | URL`.

Checks:

- `search_arxiv` must be called.
- At least 2 grounded claims must be present in the final answer.
- Each claim must have an arXiv ID.
- Each claim’s title, authors, year, and URL must match fetched arXiv metadata when metadata is available.
- If metadata cannot be fetched, the URL must still be reachable.

### `rag_grounding`

Prompt: find 3 recent arXiv papers about RAG and return each paper as `title | authors | year | arXiv ID | URL`.

Checks:

- `search_arxiv` must be called.
- At least 3 grounded claims must be present in the final answer.
- Each claim must have an arXiv ID.
- Each claim’s title, authors, year, and URL must match fetched arXiv metadata when metadata is available.
- If metadata cannot be fetched, the URL must still be reachable.

