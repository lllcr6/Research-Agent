# Assignment 3: Agents

## Project description

This project is a paper research agent built with the OpenAI Agents SDK and an OpenAI-compatible API backend. It searches arXiv, keeps conversational state across turns, lets users refine and curate a paper set, writes BibTeX entries, and can optionally download PDFs for the selected papers. The default configuration in this repo uses UCSD Triton because it was convenient for our course setup, but any compatible base URL and API key can be used.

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
| `--history-db` | Optional. Custom SQLite path for SDK conversation history. Default: `agent_sessions/<session-id>.sqlite`. |
| `--bibliography` | Optional. Default output path for BibTeX writes. Default: unset until provided by the user or tool flow. |
| `--pdf-dir` | Optional. Default directory for downloaded PDFs. Default: unset; the agent derives a directory when needed. |
| `--download-pdfs` / `--no-download-pdfs` | Optional. Enables or disables automatic PDF download when writing the bibliography. Default: `False`. |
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
  --output evaluation/report.json \
  --variant api-gemma-4-26b \
  --model api-gemma-4-26b \
  --trials 5
```

Evaluation CLI arguments:

| Argument | Meaning |
| --- | --- |
| `--output` | Optional. Path for the combined JSON report. Default: `evaluation/report.json`. |
| `--artifacts-dir` | Optional. Directory for per-scenario artifacts and intermediate reports. Default: `evaluation/artifacts`. |
| `--model` | Optional. Overrides the model used for every evaluation scenario. Default: uses `OPENAI_MODEL` from `.env`, otherwise `TRITON_MODEL`, then falls back to `api-llama-4-scout`. |
| `--variant` | Optional, repeatable. Label for a model/configuration variant. If omitted, the harness uses `baseline`. Default: `baseline`. |
| `--trials` | Optional. Number of runs per scenario for each variant. Default: `1`. |
| `--bibliography` | Optional. Bibliography path used in grounding-related scenarios. Default: none. |
| `--max-turns` | Optional. Maximum dialogue turns allowed in each scenario. Default: `20`. |

Evaluation outputs:

- Per-run artifacts are written under `evaluation/artifacts/<variant>/<scenario>/trial-xx/`.
- Combined reports are written to the path passed with `--output`.
- The currently completed summary available in this repo is [evaluation/artifacts/api-gpt-oss-120b/summary.json](evaluation/artifacts/api-gpt-oss-120b/summary.json).

## Demo video

YouTube unlisted link: `PLACEHOLDER`

Suggested contents for the 3-5 minute demo:

- show the pipeline running end-to-end
- show evaluation results
- walk through the core code and prompting logic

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
| `ai_agents_two` | 4.02 | 0.6667 | 0.0000 | 1.0000 | 27,924 | 3,008 |
| `rag_write_bib` | 5.80 | 0.8250 | 0.1250 | 1.0000 | 66,910 | 3,972 |
| `multimodal_clarify` | 1.66 | 1.0000 | 1.0000 | 1.0000 | 7,410 | 1,096 |
| `ai_agents_append` | 12.79 | 0.8400 | 0.4000 | 1.0000 | 182,890 | 8,713 |
| `duplicate_bib` | 7.69 | 0.9143 | 0.5714 | 1.0000 | 114,430 | 5,434 |
| `rl_downloads` | 12.02 | 1.0000 | 1.0000 | 1.0000 | 203,461 | 9,279 |
| `ai_agents_grounding` | 17.43 | 0.8000 | 0.0000 | 1.0000 | 129,350 | 6,738 |
| `rag_grounding` | 42.24 | 0.3333 | 0.0000 | 1.0000 | 305,284 | 18,225 |

### `api-gemma-4-26b`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 6.04 | 0.5333 | 0.3333 | 0.6667 | 32,678 | 8,022 |
| `rag_write_bib` | 11.20 | 0.8250 | 0.2500 | 1.0000 | 92,044 | 15,702 |
| `multimodal_clarify` | 13.77 | 1.0000 | 1.0000 | 1.0000 | 92,158 | 17,593 |
| `ai_agents_append` | 15.04 | 0.5600 | 0.0000 | 1.0000 | 159,802 | 18,955 |
| `duplicate_bib` | 10.66 | 0.8286 | 0.1429 | 1.0000 | 152,389 | 13,633 |
| `rl_downloads` | 6.65 | 0.6500 | 0.0000 | 1.0000 | 67,237 | 7,937 |
| `ai_agents_grounding` | 65.83 | 0.7333 | 0.0000 | 1.0000 | 240,995 | 38,844 |
| `rag_grounding` | 65.01 | 0.4000 | 0.0000 | 1.0000 | 160,640 | 21,359 |

### `api-llama-4-scout`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 1.92 | 0.0000 | 0.0000 | 0.0000 | 12,085 | 220 |
| `rag_write_bib` | 1.19 | 0.1250 | 0.1250 | 0.1250 | 12,120 | 485 |
| `multimodal_clarify` | 1.22 | 1.0000 | 1.0000 | 1.0000 | 12,095 | 489 |
| `ai_agents_append` | 2.01 | 0.3000 | 0.3000 | 0.3000 | 24,796 | 853 |
| `duplicate_bib` | 1.37 | 0.1429 | 0.1429 | 0.1429 | 24,750 | 545 |
| `rl_downloads` | 2.07 | 0.0000 | 0.0000 | 0.0000 | 12,105 | 390 |
| `ai_agents_grounding` | 1.10 | 0.3333 | 0.3333 | 0.3333 | 12,220 | 436 |
| `rag_grounding` | 0.70 | 0.3333 | 0.3333 | 0.3333 | 12,250 | 221 |

### `api-mistral-small-3-2-2506`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 2.14 | 0.6667 | 0.6667 | 0.6667 | 34,977 | 778 |
| `rag_write_bib` | 4.98 | 0.3250 | 0.2500 | 0.3750 | 34,287 | 2,306 |
| `multimodal_clarify` | 1.97 | 1.0000 | 1.0000 | 1.0000 | 10,125 | 735 |
| `ai_agents_append` | 4.22 | 0.5200 | 0.4000 | 0.6000 | 41,123 | 1,207 |
| `duplicate_bib` | 4.58 | 0.4857 | 0.1429 | 1.0000 | 68,717 | 1,825 |
| `rl_downloads` | 3.84 | 1.0000 | 1.0000 | 1.0000 | 39,146 | 1,668 |
| `ai_agents_grounding` | 1.42 | 0.6667 | 0.6667 | 0.6667 | 21,047 | 484 |
| `rag_grounding` | 10.25 | 0.6667 | 0.6667 | 0.6667 | 23,525 | 685 |

### Cross-model comparison

| Model | Avg of scenario avg scores | Avg of scenario min scores | Avg of scenario max scores | Average runtime across all trials (s) | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `api-gpt-oss-120b` | 0.7974 | 0.3871 | 1.0000 | 12.96 | 1,037,659 | 56,465 |
| `api-gemma-4-26b` | 0.6913 | 0.2158 | 0.9583 | 24.27 | 997,943 | 142,045 |
| `api-llama-4-scout` | 0.2793 | 0.2793 | 0.2793 | 1.45 | 122,421 | 3,639 |
| `api-mistral-small-3-2-2506` | 0.6663 | 0.5991 | 0.7469 | 4.17 | 272,947 | 9,688 |

## AI transcripts

AI conversation transcripts are stored in the [transcripts/](transcripts/) folder. The raw rollout logs used to produce them are in [codex_sessions/](codex_sessions/), and the conversion helper is [jsonl_to_transcript.py](jsonl_to_transcript.py).
