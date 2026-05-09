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
- The currently completed summary available in this repo is `evaluation/artifacts/api-gpt-oss-120b/summary.json`.

## Demo video

YouTube unlisted link: `PLACEHOLDER`

Suggested contents for the 3-5 minute demo:

- show the pipeline running end-to-end
- show evaluation results
- walk through the core code and prompting logic

## Eval results

Detailed cross-model analysis is still running and will be added after all experiments finish.

Current model comparison snapshot:

| Model | Status | Overall score | Notes |
| --- | --- | --- | --- |
| `api-gpt-oss-120b` | complete | `0.9048` avg across 8 scenarios | See `evaluation/artifacts/api-gpt-oss-120b/summary.json`; lowest scenario scores were `duplicate_bib` (`0.5714`) and `ai_agents_grounding` (`0.6667`). |
| `api-gemma-4-26b` | in progress | `PLACEHOLDER` | Partial artifacts are present across multiple scenarios, but there is no final `summary.json` yet. |
| `other model(s)` | pending | `PLACEHOLDER` | Add rows here after the remaining runs finish. |

Final results table and discussion: `PLACEHOLDER`

## AI transcripts

AI conversation transcripts are stored in the `transcripts/` folder. The raw rollout logs used to produce them are in `codex_sessions/`, and helper conversion code lives in `jsonl_to_transcript.py`.
