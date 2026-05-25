# Paper Research Agent

## Project description

This project is a paper research agent built with the OpenAI Agents SDK and an OpenAI-compatible API backend. It now works with either a remote endpoint or a local Ollama server. It searches arXiv, keeps conversational state across turns, lets users refine and curate a paper set, writes BibTeX entries, and can optionally download PDFs for the selected papers.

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

### 3. Configure the model backend

For local Ollama usage, copy the example file and adjust the values if needed. You can also pass `--backend ollama` on the CLI to force the local backend without relying on `MODEL_BACKEND` in the environment.

```bash
cp .env.example .env
```

`.env.example`:

```dotenv
MODEL_BACKEND=ollama
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=qwen3.5:2b
OLLAMA_API_KEY=ollama
```

Environment variable notes:

- `MODEL_BACKEND`: optional; set to `ollama` for local inference or `openai` for a remote OpenAI-compatible backend.
- `OLLAMA_BASE_URL`: optional; defaults to `http://localhost:11434/v1` when `MODEL_BACKEND=ollama`.
- `OLLAMA_MODEL`: optional; defaults to `qwen3.5:2b` when `MODEL_BACKEND=ollama`.
- `OLLAMA_API_KEY`: optional; defaults to `ollama` for local Ollama usage.
- `OPENAI_API_KEY`: required for remote OpenAI-compatible backends.
- `OPENAI_BASE_URL`: optional; defaults to `https://tritonai-api.ucsd.edu/v1` in this repo.
- `OPENAI_MODEL`: optional; sets the default model if `--model` is not passed on the CLI.
- `TRITON_API_KEY`, `TRITON_BASE_URL`, and `TRITON_MODEL` are still accepted as backward-compatible aliases.

To start Ollama locally, make sure the server is running and the model is pulled:

```bash
ollama pull qwen3.5:2b
ollama serve
```

## How to run

### Run the paper research pipeline

```bash
python paper_research_agent.py --interactive --backend ollama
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
| `--backend` | Optional. Forces the model backend for this run. Use `ollama` for local inference or `openai` for a remote OpenAI-compatible backend. |
| `--model` | Optional. Overrides the model name for this run. Default: uses `OLLAMA_MODEL` when `--backend ollama` or `MODEL_BACKEND=ollama`, otherwise `OPENAI_MODEL` from `.env`, then `TRITON_MODEL`, and finally `api-llama-4-scout`. |
| `--session-id` | Optional. Reuses an existing session or assigns a fixed ID to a new one. Default: starts a new session with an auto-generated session ID. |
| `--history-db` | Optional. Custom SQLite path for SDK conversation history. Default: `agent_sessions/<session-id>/history.sqlite`. |
| `--pdf-dir` | Optional. Default directory for downloaded PDFs. Default: unset; the agent derives a directory when needed. |
| `--interactive` | Optional flag. Keeps the pipeline running for follow-up turns. Default: `False`, but interactive mode still starts automatically when no prompt is provided. |

Interactive commands:

- `:state` prints the current session ID, selected paper list, and output paths.
- `:reset` clears the selected-paper list.
- `:quit` or `:exit` leaves the interactive session.

### Run the browser UI

The project also includes a browser interface for session-based research chats. It keeps the same session state as the CLI, but adds a sidebar for switching chats, renaming or deleting sessions, and a per-turn progress panel that shows visible tool and model activity while a turn is running.

Launch it with:

```bash
python paper_research_agent.py --web
```

You can optionally override the host and port:

```bash
python paper_research_agent.py --web --host 127.0.0.1 --port 8000
```

The web UI uses the same model settings as the CLI. For local Ollama usage, it defaults to:

- `OLLAMA_BASE_URL=http://localhost:11434/v1`
- a dropdown of available local models discovered from Ollama

The browser UI stores each session under `agent_sessions/<session-id>/` and persists turn progress there as well, so reloading the page restores the current chat history and the latest progress state.

### Run the evaluation harness

Run multiple trials for one model:

```bash
python -m evaluation \
  --backend ollama \
  --artifacts-dir evaluation/artifacts \
  --trials 5
```

Evaluation CLI arguments:

| Argument | Meaning |
| --- | --- |
| `--backend` | Optional. Forces the model backend used for every evaluation scenario. Use `ollama` for local inference or `openai` for a remote OpenAI-compatible backend. |
| `--artifacts-dir` | Optional. Directory for per-scenario artifacts and intermediate reports. Default: `evaluation/artifacts`. |
| `--model` | Optional. Overrides the model used for every evaluation scenario. Default: uses `OLLAMA_MODEL` when `--backend ollama` or `MODEL_BACKEND=ollama`, otherwise `OPENAI_MODEL` from `.env`, then `TRITON_MODEL`, and finally `api-llama-4-scout`. |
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
| `ai_agents_two` | 4.21 | 0.6667 | 0.6667 | 0.6667 | 44,406 | 3,369 |
| `rag_write_bib` | 4.93 | 0.4750 | 0.2500 | 0.7500 | 47,249 | 3,856 |
| `multimodal_clarify` | 1.19 | 1.0000 | 1.0000 | 1.0000 | 9,240 | 826 |
| `ai_agents_append` | 7.97 | 0.6400 | 0.2000 | 0.8000 | 131,730 | 6,350 |
| `duplicate_bib` | 6.82 | 0.5429 | 0.1429 | 0.8571 | 100,191 | 5,224 |
| `delete_bib_entry` | 6.11 | 0.8250 | 0.5000 | 1.0000 | 93,218 | 4,633 |
| `approval_denied_write_bib` | 3.28 | 1.0000 | 1.0000 | 1.0000 | 47,383 | 2,478 |
| `rl_downloads` | 8.66 | 0.7500 | 0.7500 | 0.7500 | 170,597 | 6,205 |
| `ai_agents_grounding` | 9.25 | 0.7882 | 0.6667 | 1.0000 | 127,651 | 5,540 |
| `rag_grounding` | 28.12 | 0.5333 | 0.0000 | 1.0000 | 304,948 | 11,514 |

### `api-gemma-4-26b`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 4.98 | 0.5333 | 0.0000 | 0.6667 | 48,242 | 7,011 |
| `rag_write_bib` | 3.32 | 0.8500 | 0.7500 | 0.8750 | 72,780 | 4,485 |
| `multimodal_clarify` | 18.80 | 1.0000 | 1.0000 | 1.0000 | 190,483 | 20,409 |
| `ai_agents_append` | 8.99 | 0.6600 | 0.1000 | 0.8000 | 183,267 | 10,824 |
| `duplicate_bib` | 5.23 | 0.7714 | 0.7143 | 0.8571 | 100,238 | 6,763 |
| `delete_bib_entry` | 3.03 | 1.0000 | 1.0000 | 1.0000 | 92,071 | 3,717 |
| `approval_denied_write_bib` | 4.38 | 0.8800 | 0.4000 | 1.0000 | 60,304 | 4,940 |
| `rl_downloads` | 6.79 | 0.6500 | 0.5000 | 0.7500 | 95,242 | 8,795 |
| `ai_agents_grounding` | 8.94 | 0.9765 | 0.9412 | 1.0000 | 78,280 | 10,393 |
| `rag_grounding` | 13.27 | 1.0000 | 1.0000 | 1.0000 | 125,961 | 15,008 |

### `api-llama-4-scout`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 0.44 | 0.0000 | 0.0000 | 0.0000 | 14,360 | 112 |
| `rag_write_bib` | 0.99 | 0.3750 | 0.3750 | 0.3750 | 14,395 | 306 |
| `multimodal_clarify` | 1.11 | 1.0000 | 1.0000 | 1.0000 | 14,370 | 428 |
| `ai_agents_append` | 1.88 | 0.1000 | 0.1000 | 0.1000 | 29,270 | 755 |
| `duplicate_bib` | 1.29 | 0.0000 | 0.0000 | 0.0000 | 29,220 | 440 |
| `delete_bib_entry` | 1.39 | 0.6250 | 0.6250 | 0.6250 | 29,235 | 485 |
| `approval_denied_write_bib` | 1.12 | 0.2000 | 0.2000 | 0.2000 | 14,375 | 385 |
| `rl_downloads` | 2.08 | 0.0000 | 0.0000 | 0.0000 | 14,380 | 390 |
| `ai_agents_grounding` | 0.57 | 0.3333 | 0.3333 | 0.3333 | 14,495 | 118 |
| `rag_grounding` | 3.64 | 0.3333 | 0.3333 | 0.3333 | 20,486 | 544 |

### `api-mistral-small-3-2-2506`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 2.95 | 0.8667 | 0.3333 | 1.0000 | 41,489 | 1,209 |
| `rag_write_bib` | 5.02 | 0.5750 | 0.5000 | 0.8750 | 51,708 | 2,302 |
| `multimodal_clarify` | 2.25 | 1.0000 | 1.0000 | 1.0000 | 15,523 | 1,003 |
| `ai_agents_append` | 5.17 | 0.4600 | 0.3000 | 0.5000 | 114,573 | 2,058 |
| `duplicate_bib` | 5.09 | 0.6286 | 0.1429 | 0.8571 | 94,805 | 2,055 |
| `delete_bib_entry` | 3.51 | 0.8000 | 0.5000 | 0.8750 | 89,173 | 1,275 |
| `approval_denied_write_bib` | 1.56 | 0.5200 | 0.2000 | 0.8000 | 23,806 | 600 |
| `rl_downloads` | 3.22 | 1.0000 | 1.0000 | 1.0000 | 48,392 | 1,355 |
| `ai_agents_grounding` | 1.39 | 0.6667 | 0.6667 | 0.6667 | 25,550 | 506 |
| `rag_grounding` | 1.82 | 0.6667 | 0.6667 | 0.6667 | 25,688 | 620 |

### Cross-model comparison

| Model | Avg of scenario avg scores | Avg of scenario min scores | Avg of scenario max scores | Average runtime across all trials (s) | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `api-gpt-oss-120b` | 0.7221 | 0.5176 | 0.8824 | 8.05 | 1,076,613 | 49,995 |
| `api-gemma-4-26b` | 0.8321 | 0.6405 | 0.8949 | 7.77 | 1,046,868 | 92,345 |
| `api-llama-4-scout` | 0.2967 | 0.2967 | 0.2967 | 1.45 | 194,586 | 3,963 |
| `api-mistral-small-3-2-2506` | 0.7184 | 0.5310 | 0.8240 | 3.20 | 530,707 | 12,983 |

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
