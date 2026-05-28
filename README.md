# Paper Research Agent

Paper Research Agent is a local paper research chat app. It can work with either:

- [Ollama](https://ollama.com/) for local inference
- an `OpenAI-compatible` API such as the UCSD Triton endpoint

The packaged app launches a browser UI and stores chat sessions locally on your machine.

## Setup

1. Download the latest [`.dmg` release](dist/Paper%20Research%20Agent.dmg).
2. Open the mounted disk image and drag `Paper Research Agent.app` into `Applications`.
3. Launch the app from `Applications`.
4. If you want local Ollama support, install [Ollama](https://ollama.com/) separately and pull at least one model first.

Example:

```bash
ollama pull qwen3.5:2b
```

## How To Run

1. Open `Paper Research Agent.app`.
2. Click `Settings`.
3. Choose one backend:
   - [Ollama](https://ollama.com/)
   - `LLM API`
4. Fill in the settings for that backend.
   - `Ollama`: set the local Ollama base URL and pick a pulled local model.
   - `LLM API`: set `api_base_url`, `api_key`, and a model name.
5. Click `Save Settings`.
6. Click `New Chat` and start talking to the agent.

## Local Session Storage

Chats are saved locally under:

```text
~/Library/Application Support/paper-research-agent/agent_sessions
```

Each session gets its own folder inside `agent_sessions/`.

## Development Notes

If you are working from source and want to launch the web UI directly:

```bash
python paper_research_agent.py --web --host 127.0.0.1 --port 8000
```

For build instructions, see [BUILD_DMG.md](BUILD_DMG.md).


## Demo video

YouTube unlisted link: `https://www.youtube.com/watch?v=k-pLyCm3fco`


## AI transcripts

AI conversation transcripts are stored in the [transcripts/](transcripts/) folder.

## Run the evaluation harness

See [evaluation/README.md](evaluation/README.md) for the evaluation command, CLI arguments, and output layout.

## Eval results

The tables below are taken from:

- [evaluation/artifacts/api-gpt-oss-120b/summary.json](evaluation/artifacts/api-gpt-oss-120b/summary.json)
- [evaluation/artifacts/api-gemma-4-26b/summary.json](evaluation/artifacts/api-gemma-4-26b/summary.json)
- [evaluation/artifacts/gemma4-e2b/summary.json](evaluation/artifacts/gemma4-e2b/summary.json)
- [evaluation/artifacts/qwen3-5-2b/summary.json](evaluation/artifacts/qwen3-5-2b/summary.json)

Each scenario row aggregates the five trials for that scenario.

### `api-gpt-oss-120b`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 3.13 | 0.6667 | 0.6667 | 0.6667 | 40,258 | 2,581 |
| `rag_write_bib` | 4.42 | 0.7000 | 0.3750 | 0.8750 | 56,132 | 3,704 |
| `multimodal_clarify` | 1.33 | 1.0000 | 1.0000 | 1.0000 | 9,585 | 1,056 |
| `ai_agents_append` | 9.35 | 0.8000 | 0.8000 | 0.8000 | 146,248 | 6,919 |
| `duplicate_bib` | 5.47 | 0.5143 | 0.1429 | 0.7143 | 80,719 | 4,630 |
| `delete_bib_entry` | 4.88 | 0.7750 | 0.6250 | 0.8750 | 69,947 | 4,230 |
| `approval_denied_write_bib` | 3.28 | 1.0000 | 1.0000 | 1.0000 | 47,383 | 2,478 |
| `rl_downloads` | 4.82 | 0.7500 | 0.7500 | 0.7500 | 52,511 | 3,487 |
| `ai_agents_grounding` | 5.10 | 0.9765 | 0.8824 | 1.0000 | 83,882 | 3,624 |
| `rag_grounding` | 5.60 | 0.9917 | 0.9583 | 1.0000 | 80,492 | 4,268 |

### `api-gemma-4-26b`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 3.12 | 0.8000 | 0.0000 | 1.0000 | 32,201 | 4,156 |
| `rag_write_bib` | 3.07 | 0.8250 | 0.3750 | 1.0000 | 53,133 | 4,035 |
| `multimodal_clarify` | 14.95 | 1.0000 | 1.0000 | 1.0000 | 76,590 | 14,492 |
| `ai_agents_append` | 14.63 | 0.9200 | 0.6000 | 1.0000 | 151,691 | 17,969 |
| `duplicate_bib` | 5.23 | 0.8857 | 0.8571 | 1.0000 | 89,799 | 5,669 |
| `delete_bib_entry` | 6.73 | 0.9000 | 0.5000 | 1.0000 | 86,730 | 6,171 |
| `approval_denied_write_bib` | 3.35 | 1.0000 | 1.0000 | 1.0000 | 37,637 | 2,313 |
| `rl_downloads` | 4.61 | 0.7500 | 0.7500 | 0.7500 | 53,207 | 4,051 |
| `ai_agents_grounding` | 196.84 | 0.8431 | 0.6667 | 1.0000 | 78,885 | 7,221 |
| `rag_grounding` | 9.46 | 1.0000 | 1.0000 | 1.0000 | 81,137 | 7,057 |

### `gemma4-e2b`

This run uses the Ollama model [`gemma4:e2b`](https://ollama.com/library/gemma4:e2b).

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 22.71 | 0.8000 | 0.0000 | 1.0000 | 34,913 | 4,780 |
| `rag_write_bib` | 27.12 | 1.0000 | 1.0000 | 1.0000 | 58,607 | 5,491 |
| `multimodal_clarify` | 23.16 | 0.8000 | 0.5000 | 1.0000 | 29,242 | 4,998 |
| `ai_agents_append` | 40.79 | 0.4800 | 0.0000 | 0.8000 | 99,585 | 7,926 |
| `duplicate_bib` | 37.54 | 1.0000 | 1.0000 | 1.0000 | 85,974 | 7,790 |
| `delete_bib_entry` | 32.95 | 0.9750 | 0.8750 | 1.0000 | 85,924 | 6,731 |
| `approval_denied_write_bib` | 26.29 | 1.0000 | 1.0000 | 1.0000 | 42,966 | 5,440 |
| `rl_downloads` | 25.29 | 0.6000 | 0.0000 | 0.7500 | 45,097 | 5,289 |
| `ai_agents_grounding` | 17.94 | 0.7333 | 0.3333 | 1.0000 | 25,361 | 3,526 |
| `rag_grounding` | 27.88 | 0.8265 | 0.7500 | 0.9412 | 33,639 | 5,154 |

### `qwen3-5-2b`

This run uses the Ollama model [`qwen3.5:2b`](https://ollama.com/library/qwen3.5:2b).

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 55.19 | 1.0000 | 1.0000 | 1.0000 | 56,006 | 6,089 |
| `rag_write_bib` | 81.66 | 0.5750 | 0.3750 | 0.8750 | 79,176 | 8,829 |
| `multimodal_clarify` | 87.44 | 1.0000 | 1.0000 | 1.0000 | 87,267 | 8,609 |
| `ai_agents_append` | 154.62 | 0.5200 | 0.3000 | 0.9000 | 121,883 | 15,776 |
| `duplicate_bib` | 129.26 | 0.4000 | 0.2857 | 0.4286 | 136,482 | 12,590 |
| `delete_bib_entry` | 117.45 | 0.4250 | 0.0000 | 0.6250 | 142,004 | 12,316 |
| `approval_denied_write_bib` | 49.92 | 0.9200 | 0.6000 | 1.0000 | 45,548 | 5,580 |
| `rl_downloads` | 92.36 | 0.4000 | 0.0000 | 0.7500 | 79,688 | 8,861 |
| `ai_agents_grounding` | 534.08 | 0.7333 | 0.0000 | 1.0000 | 107,977 | 8,781 |
| `rag_grounding` | 419.73 | 0.7000 | 0.6667 | 0.8333 | 113,254 | 20,041 |

### Cross-model comparison

| Model | Avg of scenario avg scores | Avg of scenario min scores | Avg of scenario max scores | Average runtime across all trials (s) | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `api-gpt-oss-120b` | 0.8174 | 0.7200 | 0.8681 | 4.77 | 661,876 | 37,373 |
| `api-gemma-4-26b` | 0.8924 | 0.6749 | 0.9750 | 26.20 | 741,010 | 73,134 |
| `gemma4-e2b` | 0.8215 | 0.5458 | 0.9491 | 28.17 | 541,308 | 57,125 |
| `qwen3-5-2b` | 0.6673 | 0.4227 | 0.8412 | 172.17 | 969,285 | 107,472 |
