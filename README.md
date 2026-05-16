# Paper Research Agent

## Project description

This project is a paper research agent built with the OpenAI Agents SDK and an OpenAI-compatible API backend. It searches arXiv, keeps conversational state across turns, lets users refine and curate a paper set, writes BibTeX entries, and can optionally download PDFs for the selected papers. 

## Repository structure

- `paper_research_agent.py`: top-level CLI entrypoint for the research pipeline.
- `paper_research/`: agent implementation, tools, session handling, and config.
- `evaluation/`: evaluation harness and scenario runners.
- `evaluation/artifacts/`: per-model evaluation outputs and summaries.
- `transcripts/`: exported AI conversation transcripts.

## Setup

### 1. Create a conda environment

```bash
conda create -n paper-research-agent python=3.12 -y
conda activate paper-research-agent
```

### 2. Install dependencies from `requirements.txt`

```bash
pip install -r requirements.txt
```

### 3. Configure API keys

Copy the example file and fill in your real credentials locally:

```bash
cp .env.example .env
```

`.env.example`:

```dotenv
OPENAI_API_KEY=your-openai-compatible-api-key-here
OPENAI_BASE_URL=https://tritonai-api.ucsd.edu/v1
OPENAI_MODEL=api-llama-4-scout
```

Environment variable notes:

- `OPENAI_API_KEY`: required; used to authenticate to the OpenAI-compatible endpoint.
- `OPENAI_BASE_URL`: optional; defaults to `https://tritonai-api.ucsd.edu/v1` in this repo.
- `OPENAI_MODEL`: optional; sets the default model if `--model` is not passed on the CLI.
- `TRITON_API_KEY`, `TRITON_BASE_URL`, and `TRITON_MODEL` are still accepted as backward-compatible aliases.

## How to run

### Run the paper research pipeline

```bash
python paper_research_agent.py --interactive
```

Interactive mode starts a conversational research session that keeps context across follow-up turns. The agent prints a session ID at startup; you can reuse it later to continue the same session state.

Resume a previous interactive session:

```bash
python paper_research_agent.py --interactive --session-id demo-session
```

Pipeline CLI arguments:

| Argument | Meaning |
| --- | --- |
| `prompt` | Optional. Free-form user request. If omitted, the program enters interactive mode. Default: none. |
| `--model` | Optional. Overrides the model name for this run. Default: uses `OPENAI_MODEL` from `.env`, otherwise `TRITON_MODEL`, then falls back to `api-llama-4-scout`. |
| `--session-id` | Optional. Reuses an existing session or assigns a fixed ID to a new one. Default: starts a new session with an auto-generated session ID. |
| `--history-db` | Optional. Custom SQLite path for SDK conversation history. Default: `agent_sessions/<session-id>/history.sqlite`. |
| `--pdf-dir` | Optional. Default directory for downloaded PDFs. Default: unset; the agent derives a directory when needed. |
| `--interactive` | Optional flag. Keeps the pipeline running for follow-up turns. Default: `False`, but interactive mode still starts automatically when no prompt is provided. |

Interactive commands:

- `:state` prints the current session ID, selected paper list, and output paths.
- `:reset` clears the selected-paper list.
- `:quit` or `:exit` leaves the interactive session.

### Run the evaluation harness

Run multiple trials for one model:

```bash
python -m evaluation \
  --artifacts-dir evaluation/artifacts \
  --model api-gemma-4-26b \
  --trials 5
```

Evaluation CLI arguments:

| Argument | Meaning |
| --- | --- |
| `--artifacts-dir` | Optional. Directory for per-scenario artifacts and intermediate reports. Default: `evaluation/artifacts`. |
| `--model` | Optional. Overrides the model used for every evaluation scenario. Default: uses `OPENAI_MODEL` from `.env`, otherwise `TRITON_MODEL`, then falls back to `api-llama-4-scout`. |
| `--trials` | Optional. Number of runs per scenario for the model. Default: `1`. |
| `--bibliography` | Optional. Bibliography path used in grounding-related scenarios. Default: none. |
| `--max-turns` | Optional. Maximum dialogue turns allowed in each scenario. Default: `20`. |

Evaluation outputs:

- Per-run artifacts are written under `evaluation/artifacts/<model>/<scenario>/trial-xx/`.
- Each model writes its summary to `evaluation/artifacts/<model>/summary.json`.

## Demo video

YouTube unlisted link: `https://www.youtube.com/watch?v=k-pLyCm3fco`

## Eval results

The tables below are taken from:

- [evaluation/artifacts/api-gpt-oss-120b/summary.json](evaluation/artifacts/api-gpt-oss-120b/summary.json)
- [evaluation/artifacts/api-gemma-4-26b/summary.json](evaluation/artifacts/api-gemma-4-26b/summary.json)
- [evaluation/artifacts/api-llama-4-scout/summary.json](evaluation/artifacts/api-llama-4-scout/summary.json)
- [evaluation/artifacts/api-mistral-small-3-2-2506/summary.json](evaluation/artifacts/api-mistral-small-3-2-2506/summary.json)

Each scenario row aggregates the five trials for that scenario.

### `api-gpt-oss-120b`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 4.17 | 0.6667 | 0.6667 | 0.6667 | 37,718 | 3,277 |
| `rag_write_bib` | 4.36 | 0.4500 | 0.2500 | 0.7500 | 42,731 | 3,556 |
| `multimodal_clarify` | 1.64 | 1.0000 | 1.0000 | 1.0000 | 22,504 | 1,223 |
| `ai_agents_append` | 7.44 | 0.4200 | 0.2000 | 0.8000 | 100,775 | 5,927 |
| `duplicate_bib` | 6.17 | 0.3429 | 0.0000 | 0.8571 | 76,180 | 4,514 |
| `rl_downloads` | 9.95 | 0.7500 | 0.7500 | 0.7500 | 194,244 | 7,199 |
| `ai_agents_grounding` | 11.85 | 0.8549 | 0.6667 | 1.0000 | 151,693 | 6,145 |
| `rag_grounding` | 70.43 | 1.0000 | 1.0000 | 1.0000 | 516,759 | 18,447 |

### `api-gemma-4-26b`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 2.92 | 0.5333 | 0.0000 | 0.6667 | 32,391 | 3,974 |
| `rag_write_bib` | 4.15 | 0.8500 | 0.7500 | 0.8750 | 63,455 | 5,975 |
| `multimodal_clarify` | 14.81 | 1.0000 | 1.0000 | 1.0000 | 136,399 | 16,488 |
| `ai_agents_append` | 8.57 | 0.8200 | 0.7000 | 1.0000 | 177,045 | 11,283 |
| `duplicate_bib` | 7.33 | 0.8000 | 0.7143 | 0.8571 | 117,688 | 9,368 |
| `rl_downloads` | 5.56 | 0.6500 | 0.5000 | 0.7500 | 72,407 | 7,274 |
| `ai_agents_grounding` | 12.61 | 1.0000 | 1.0000 | 1.0000 | 113,845 | 14,597 |
| `rag_grounding` | 36.87 | 1.0000 | 1.0000 | 1.0000 | 339,530 | 45,079 |

### `api-llama-4-scout`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 0.49 | 0.0000 | 0.0000 | 0.0000 | 11,510 | 120 |
| `rag_write_bib` | 0.93 | 0.3750 | 0.3750 | 0.3750 | 11,545 | 305 |
| `multimodal_clarify` | 1.00 | 1.0000 | 1.0000 | 1.0000 | 11,520 | 416 |
| `ai_agents_append` | 1.81 | 0.1000 | 0.1000 | 0.1000 | 23,570 | 755 |
| `duplicate_bib` | 1.17 | 0.0000 | 0.0000 | 0.0000 | 23,524 | 444 |
| `rl_downloads` | 0.96 | 0.0000 | 0.0000 | 0.0000 | 11,530 | 390 |
| `ai_agents_grounding` | 17.40 | 0.3333 | 0.3333 | 0.3333 | 11,645 | 8,491 |
| `rag_grounding` | 1.32 | 0.3333 | 0.3333 | 0.3333 | 11,675 | 544 |

### `api-mistral-small-3-2-2506`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 2.12 | 0.0000 | 0.0000 | 0.0000 | 34,102 | 816 |
| `rag_write_bib` | 4.38 | 0.4000 | 0.3750 | 0.5000 | 40,213 | 1,828 |
| `multimodal_clarify` | 1.51 | 1.0000 | 1.0000 | 1.0000 | 9,830 | 693 |
| `ai_agents_append` | 4.99 | 0.2600 | 0.1000 | 0.5000 | 65,929 | 2,083 |
| `duplicate_bib` | 3.77 | 0.3429 | 0.0000 | 0.8571 | 66,248 | 1,483 |
| `rl_downloads` | 3.12 | 1.0000 | 1.0000 | 1.0000 | 46,026 | 1,327 |
| `ai_agents_grounding` | 1.70 | 0.6667 | 0.6667 | 0.6667 | 20,451 | 506 |
| `rag_grounding` | 1.56 | 0.6667 | 0.6667 | 0.6667 | 20,545 | 562 |

### Cross-model comparison

| Model | Avg of scenario avg scores | Avg of scenario min scores | Avg of scenario max scores | Average runtime across all trials (s) | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `api-gpt-oss-120b` | 0.6856 | 0.5667 | 0.8530 | 14.50 | 1,142,604 | 50,288 |
| `api-gemma-4-26b` | 0.8317 | 0.7080 | 0.8936 | 11.60 | 1,052,760 | 114,038 |
| `api-llama-4-scout` | 0.2677 | 0.2677 | 0.2677 | 3.14 | 116,519 | 11,465 |
| `api-mistral-small-3-2-2506` | 0.5420 | 0.4760 | 0.6488 | 2.89 | 303,344 | 9,298 |

## AI transcripts

AI conversation transcripts are stored in the [transcripts/](transcripts/) folder.

## New tool: cancel selected paper

### Goal

Add a new tool that removes one specified paper from the current selected-paper list by arXiv ID. This is meant for follow-up turns such as "remove 2501.01234 from the selected papers" without forcing the agent to replace the whole selection manually.

The tool should require user approval before it mutates the saved selection state.

### Tool name

`unselect_paper`

### Behavior

- Input one arXiv ID.
- Normalize the ID the same way the existing session logic already does for selection and lookup.
- If the normalized ID is currently in `session.selected_ids`, remove that item from the selected list, save session state, and return a success result.
- If the paper is not currently selected, do not raise an error. Return a non-failing result saying that the paper was not in the selected-paper list.
- Only remove the matching selected entry. Do not clear the full selection and do not modify bibliography files or downloaded PDFs.
- If the user asks to remove multiple papers, the agent should call `unselect_paper` once per arXiv ID.

### Input / output contract

Python signature:

```python
@function_tool(needs_approval=True)
def unselect_paper(
    ctx: RunContextWrapper[ResearchContext],
    arxiv_id: str,
) -> dict[str, Any]:
```

Docstring:

```python
"""Remove one paper from the current selected-paper list by arXiv ID.

Use this when the user explicitly asks to remove, unselect, or cancel one
previously selected paper without replacing the whole current selection.

This tool changes session state and therefore requires approval.

Parameters:
- `arxiv_id`: The arXiv ID of the paper to remove from the current selection.
"""
```

Return shape:

```python
{
    "status": "removed" | "not_found",
    "arxiv_id": "<user input or normalized id>",
    "selected_ids": [...],
    "selected_papers": [...],
}
```

Result semantics:

- `status="removed"`: the paper existed in the current selected list and was removed successfully.
- `status="not_found"`: the paper was not present in the current selected list, so nothing changed.

This matches the desired product behavior: return either success or "the paper was not in the selected papers".

### Implementation files

- `paper_research/tools.py`
  Defines the new tool function, marks it with `needs_approval=True`, updates session state, saves, and returns the structured result.
- `paper_research/agent.py`
  Registers the tool in `build_agent(...).tools` and updates `SYSTEM_PROMPT` so the model knows when to use it.
- `paper_research/session.py`
  Holds the normalized-ID removal helper `remove_selected_paper(arxiv_id: str) -> bool` so selection mutation logic stays centralized.
- `tests/test_tools.py`
  Covers:
  - removing an actually selected paper,
  - attempting to remove a paper that is not selected,
  - normalization behavior if the selected ID and requested ID use different raw forms.

### Prompt changes

`paper_research/agent.py` `SYSTEM_PROMPT` is updated in the Selection section so the agent knows this tool exists and when to use it.

Current guidance:

- If the user asks to remove one paper from the current selected set, use `unselect_paper` instead of resetting or overwriting the full selection.
- Use `select_papers` when defining the full current working set after search.
- Use `unselect_paper` only for targeted removal of one already selected paper.
- Do not use `reset_selection` when the user only wants to remove one paper.

### Approval behavior

The tool should be gated with `needs_approval=True` because it mutates saved session state. The expected UX is consistent with the existing approved-write flow:

- the run pauses before the tool executes,
- the CLI asks the user for approval,
- if approved, the run resumes and performs the removal,
- if denied, the selected-paper list remains unchanged.

### Notes on naming

`unselect_paper` is the clearest pair with the existing `select_papers` tool and matches the user intent of "cancel selection". Another possible name is `remove_selected_paper`, but `unselect_paper` is shorter and maps more directly to the current selection workflow.

## New tool: delete one bibliography entry

### Goal

Add a new tool that removes one specified paper entry from a user-specified `.bib` or `.bibtex` file by arXiv ID. This is for follow-up requests such as "remove 2501.01234 from `./references.bib`" so the user no longer has to edit the bibliography file manually.

Because this tool mutates a bibliography file on disk, it should require user approval before execution.

### Tool name

`remove_bibliography_entry`

### Behavior

- Input an exact bibliography file path and one arXiv ID.
- Validate the path using the same bibliography-path rules as `write_bibliography`.
- Normalize the input arXiv ID before matching.
- Parse the target bibliography file and remove the matching entry if present.
- Match by the normalized arXiv ID encoded in the entry, rather than by exact raw text only, so `2501.01234v2` can match an entry stored as `2501.01234`.
- If the file does not contain a matching paper, do not fail the whole tool call. Return a non-failing result saying that the bibliography did not contain that paper.
- Only modify the specified bibliography file. Do not change selected session papers, downloaded PDFs, or any other bibliography files.

### Input / output contract

Python signature:

```python
@function_tool(needs_approval=True)
def remove_bibliography_entry(
    ctx: RunContextWrapper[ResearchContext],
    path: str,
    arxiv_id: str,
) -> dict[str, Any]:
```

Docstring:

```python
"""Remove one paper entry from a bibliography file by arXiv ID.

Use this when the user explicitly asks to delete one paper from an existing
.bib or .bibtex file.

This tool changes a bibliography file on disk and therefore requires approval.

Parameters:
- `path`: Exact `.bib` or `.bibtex` file to modify.
- `arxiv_id`: The arXiv ID of the paper entry to remove.
"""
```

Return shape:

```python
{
    "status": "removed" | "not_found",
    "path": "<exact bibliography path>",
    "arxiv_id": "<user input or normalized id>",
    "removed_ids": [...],
}
```

Result semantics:

- `status="removed"`: the bibliography file contained the matching entry and it was deleted successfully.
- `status="not_found"`: the bibliography file did not contain that paper, so nothing changed.

### Implementation files

- `paper_research/tools.py`
  Defines the approval-gated tool entrypoint, normalizes inputs, validates the path, calls the bibliography-layer delete helper, and returns the structured result.
- `paper_research/bibliography.py`
  Holds the helper logic to parse a `.bib`/`.bibtex` file, identify entries associated with a normalized arXiv ID, remove the matching entry, and write the updated file back safely.
- `paper_research/agent.py`
  Registers the tool in `build_agent(...).tools` and updates the prompt so the model knows when to use it instead of asking the user to edit the file manually.
- `tests/test_tools.py`
  Covers tool-level and file-level deletion behavior, including successful deletion and `not_found`.
- `tests/` bibliography-focused tests
  Covers removing one entry while preserving the other entries and surrounding formatting as much as possible.

### Prompt changes

`paper_research/agent.py` `SYSTEM_PROMPT` is updated so the agent knows:

- if the user asks to delete or remove one paper from an existing bibliography file, use `remove_bibliography_entry`,
- always require an exact `.bib` or `.bibtex` path before calling it,
- do not use `write_bibliography` as a workaround for single-entry deletion,
- do not ask the user to edit the bibliography file manually when this tool can handle the request.

### Approval behavior

The tool should be gated with `needs_approval=True` because it modifies a bibliography file on disk. The expected UX is:

- the run pauses before the tool executes,
- the CLI asks the user for approval,
- if approved, the run resumes and removes the matching bibliography entry,
- if denied, the bibliography file stays unchanged.

### Notes on scope

This tool is intentionally for one targeted deletion from one explicit file path. If the user later wants bulk deletion, the agent can call this tool multiple times, once per arXiv ID, similar to how `unselect_paper` handles multiple selected-paper removals.
