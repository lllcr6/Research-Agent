# Paper Research Agent

## Project description

This project is a paper research agent built with the OpenAI Agents SDK and an OpenAI-compatible API backend. It now works with either a remote endpoint or a local Ollama server. It searches arXiv, keeps conversational state across turns, lets users refine and curate a paper set, writes BibTeX entries, and can optionally download PDFs for the selected papers.

## Installable app workflow

The packaged app is meant to launch the browser UI directly, while still supporting both local Ollama and cloud/OpenAI-compatible APIs when you configure them in Settings. On macOS, the distributable build is a `.dmg` that contains the app bundle.

1. Install the packaged app or run `pip install .` in this repository.
2. Start the app with `paper-research-app`.
3. The browser UI opens automatically on localhost.
4. If you want local inference, install and start Ollama separately first. Ollama is not bundled with the app.
5. Use the Settings panel to choose either Ollama or a cloud/OpenAI-compatible API backend.
6. Your chats and session state stay on your machine in the app data directory.

## Create the macOS DMG

From a fresh checkout on macOS, you can build the distributable `.dmg` like this:

```bash
python3 -m pip install --upgrade ".[macos]"
bash scripts/build_macos_dmg.sh
```

That creates a macOS app bundle and wraps it into `dist/Paper Research Agent.dmg`. You can mount that disk image and drag the app into `Applications`, or test the bundle directly from `dist/Paper Research Agent.app`.

```bash
open "dist/Paper Research Agent.dmg"
```

The same packaging setup still supports local Python installation for development:

```bash
python3 -m pip install .
```

After installing the package locally, start the app with:

```bash
paper-research-app
```

## Repository structure

- `paper_research_agent.py`: legacy CLI entrypoint for the research pipeline.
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

### Run the browser UI from source

The project also includes a browser interface for session-based research chats. It keeps the same session state as the CLI, but adds a sidebar for switching chats, renaming or deleting sessions, and a per-turn progress panel that shows visible tool and model activity while a turn is running.

Launch it from the source tree with:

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

The browser UI stores each session under the app data directory in an `agent_sessions/<session-id>/` folder and persists turn progress there as well, so reloading the page restores the current chat history and the latest progress state.

If you installed the packaged app instead of running from source, use `paper-research-app` to launch the same browser UI.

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
