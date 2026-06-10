# Paper Research Agent
<p align="center">

  <img src="icon.png" alt="Paper Research Agent icon" width="160" />

</p>
Paper Research Agent is a local paper research chat app. It can work with either:

- Ollama for local inference
- an `OpenAI-compatible` API such as the UCSD Triton endpoint(https://tritonai-api.ucsd.edu/v1) or OpenAI API (https://api.openai.com/v1)

The packaged app launches a browser UI and stores chat sessions locally on your machine.

## Setup

For a more detailed step-by-step install and launch guide, see [DEMO.md](DEMO.md).

1. Download the latest [`.dmg` release](dist/Paper%20Research%20Agent.dmg).
2. Open the mounted disk image and drag `Paper Research Agent.app` into `Applications`.
3. Launch the app from `Applications`.
4. If you want local Ollama support, install [Ollama](https://ollama.com/) separately and pull at least one model first.

Example:

```bash
ollama pull gemma4:e2b
```

## How To Run

For screenshots, path-selection details, and API-key setup instructions, see [DEMO.md](DEMO.md).

### Run the app built from .dmg
1. Open `Paper Research Agent.app`.
2. Click `Settings`.
3. Choose one backend:
   - `Ollama`
   - `LLM API`
4. Fill in the settings for that backend.
   - `Ollama`: set the local Ollama base URL and pick a pulled local model.
   - `LLM API`: set `api_base_url`, `api_key`, and a model name.
5. Click `Save Settings`.
6. Click `New Chat` and start talking to the agent.

### Run from source

If you are working from source and want to launch the web UI directly:

```bash
python paper_research_agent.py --web --host 127.0.0.1 --port 8000
```

For build instructions, see [BUILD_DMG.md](BUILD_DMG.md).


## Demo video

Initial demo link: `https://youtu.be/hiqeEphghYE`
Final demo video : `https://youtu.be/fx-uyPVQg4g`


## AI transcripts

AI conversation transcripts are stored in the [transcripts/](transcripts/) folder.

## Run the evaluation harness

See [evaluation/README.md](evaluation/README.md) for the evaluation command, CLI arguments, and output layout.

## Eval results

The tables below are taken from:

- [evaluation/artifacts/api-gpt-oss-120b/summary.json](evaluation/artifacts/api-gpt-oss-120b/summary.json)
- [evaluation/artifacts/api-gemma-4-26b/summary.json](evaluation/artifacts/api-gemma-4-26b/summary.json)
- [evaluation/artifacts/gpt-5-4/summary.json](evaluation/artifacts/gpt-5-4/summary.json)
- [evaluation/artifacts/gpt-5-4-mini/summary.json](evaluation/artifacts/gpt-5-4-mini/summary.json)
- [evaluation/artifacts/gpt-5-4-nano/summary.json](evaluation/artifacts/gpt-5-4-nano/summary.json)
- [evaluation/artifacts/gemma4-e2b/summary.json](evaluation/artifacts/gemma4-e2b/summary.json)
- [evaluation/artifacts/gemma4-e4b/summary.json](evaluation/artifacts/gemma4-e4b/summary.json)
- [evaluation/artifacts/qwen3-5-2b/summary.json](evaluation/artifacts/qwen3-5-2b/summary.json)
- [evaluation/artifacts/qwen3-5-4b/summary.json](evaluation/artifacts/qwen3-5-4b/summary.json)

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

### `gemma4:e2b`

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

### `gemma4:e4b`

This run uses the Ollama model [`gemma4:e4b`](https://ollama.com/library/gemma4:e4b).

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 56.82 | 0.8000 | 0.0000 | 1.0000 | 32,506 | 6,121 |
| `rag_write_bib` | 56.31 | 0.4750 | 0.3750 | 0.5000 | 18,793 | 7,038 |
| `multimodal_clarify` | 64.92 | 0.9000 | 0.5000 | 1.0000 | 37,844 | 7,341 |
| `ai_agents_append` | 73.02 | 0.3800 | 0.3000 | 0.4000 | 62,769 | 8,235 |
| `duplicate_bib` | 71.04 | 0.1714 | 0.0000 | 0.8571 | 53,031 | 8,675 |
| `delete_bib_entry` | 63.45 | 0.6750 | 0.3750 | 1.0000 | 62,075 | 7,605 |
| `approval_denied_write_bib` | 49.75 | 1.0000 | 1.0000 | 1.0000 | 39,844 | 5,788 |
| `rl_downloads` | 66.61 | 0.5500 | 0.2500 | 0.7500 | 31,502 | 8,135 |
| `ai_agents_grounding` | 48.07 | 0.8000 | 0.6667 | 1.0000 | 32,885 | 5,501 |
| `rag_grounding` | 70.98 | 0.8533 | 0.6000 | 1.0000 | 36,888 | 7,807 |

### `qwen3.5:2b`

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

### `gpt-5.4`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 6.08 | 0.6667 | 0.6667 | 0.6667 | 39,973 | 954 |
| `rag_write_bib` | 8.13 | 0.8000 | 0.5000 | 0.8750 | 57,975 | 1,446 |
| `multimodal_clarify` | 4.54 | 1.0000 | 1.0000 | 1.0000 | 15,305 | 897 |
| `ai_agents_append` | 9.10 | 0.3800 | 0.1000 | 0.8000 | 80,299 | 1,924 |
| `duplicate_bib` | 9.25 | 0.6857 | 0.0000 | 0.8571 | 82,321 | 1,628 |
| `delete_bib_entry` | 9.19 | 1.0000 | 1.0000 | 1.0000 | 93,478 | 1,332 |
| `approval_denied_write_bib` | 5.36 | 1.0000 | 1.0000 | 1.0000 | 33,786 | 586 |
| `rl_downloads` | 6.64 | 0.7500 | 0.7500 | 0.7500 | 46,068 | 1,310 |
| `ai_agents_grounding` | 10.07 | 1.0000 | 1.0000 | 1.0000 | 112,273 | 1,626 |
| `rag_grounding` | 9.92 | 1.0000 | 1.0000 | 1.0000 | 85,299 | 1,499 |

### `gpt-5.4-mini`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 2.98 | 0.6667 | 0.6667 | 0.6667 | 39,429 | 873 |
| `rag_write_bib` | 4.45 | 0.8750 | 0.8750 | 0.8750 | 55,366 | 878 |
| `multimodal_clarify` | 5.39 | 0.8000 | 0.5000 | 1.0000 | 45,331 | 1,312 |
| `ai_agents_append` | 8.75 | 0.8000 | 0.8000 | 0.8000 | 138,875 | 1,808 |
| `duplicate_bib` | 7.84 | 0.8571 | 0.8571 | 0.8571 | 83,172 | 1,366 |
| `delete_bib_entry` | 8.35 | 1.0000 | 1.0000 | 1.0000 | 82,838 | 1,229 |
| `approval_denied_write_bib` | 3.71 | 1.0000 | 1.0000 | 1.0000 | 40,048 | 602 |
| `rl_downloads` | 5.86 | 0.7500 | 0.7500 | 0.7500 | 51,422 | 1,256 |
| `ai_agents_grounding` | 3.93 | 1.0000 | 1.0000 | 1.0000 | 83,715 | 1,146 |
| `rag_grounding` | 7.39 | 1.0000 | 1.0000 | 1.0000 | 116,606 | 2,242 |

### `gpt-5.4-nano`

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 8.17 | 0.6000 | 0.3333 | 0.6667 | 40,133 | 900 |
| `rag_write_bib` | 4.78 | 0.7250 | 0.5000 | 0.8750 | 46,850 | 1,230 |
| `multimodal_clarify` | 3.65 | 1.0000 | 1.0000 | 1.0000 | 38,805 | 1,115 |
| `ai_agents_append` | 9.70 | 0.7800 | 0.7000 | 0.8000 | 141,380 | 1,885 |
| `duplicate_bib` | 6.06 | 0.8571 | 0.8571 | 0.8571 | 83,005 | 1,336 |
| `delete_bib_entry` | 5.70 | 0.9250 | 0.6250 | 1.0000 | 80,575 | 1,402 |
| `approval_denied_write_bib` | 3.10 | 1.0000 | 1.0000 | 1.0000 | 40,242 | 560 |
| `rl_downloads` | 8.20 | 0.7500 | 0.7500 | 0.7500 | 58,855 | 1,250 |
| `ai_agents_grounding` | 3.75 | 1.0000 | 1.0000 | 1.0000 | 75,375 | 1,015 |
| `rag_grounding` | 4.63 | 0.9667 | 0.9167 | 1.0000 | 71,219 | 1,222 |

### `qwen3.5:4b`

This run uses the Ollama model [`qwen3.5:4b`](https://ollama.com/library/qwen3.5:4b).

| Scenario | Average runtime (s) | Average score | Min score | Max score | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ai_agents_two` | 100.19 | 0.6667 | 0.0000 | 1.0000 | 50,452 | 4,920 |
| `rag_write_bib` | 132.53 | 0.5250 | 0.3750 | 0.8750 | 65,559 | 6,578 |
| `multimodal_clarify` | 187.03 | 0.9000 | 0.5000 | 1.0000 | 93,029 | 8,614 |
| `ai_agents_append` | 233.85 | 0.2600 | 0.1000 | 0.4000 | 133,106 | 9,629 |
| `duplicate_bib` | 265.15 | 0.5714 | 0.0000 | 0.8571 | 139,737 | 12,027 |
| `delete_bib_entry` | 191.35 | 0.6000 | 0.5000 | 0.7500 | 127,848 | 8,090 |
| `approval_denied_write_bib` | 72.40 | 0.6400 | 0.4000 | 1.0000 | 40,096 | 4,233 |
| `rl_downloads` | 122.12 | 0.4500 | 0.2500 | 0.7500 | 62,222 | 7,232 |
| `ai_agents_grounding` | 125.65 | 0.8718 | 0.6667 | 1.0000 | 39,906 | 7,342 |
| `rag_grounding` | 261.45 | 0.6510 | 0.5625 | 0.6818 | 35,493 | 8,334 |

### Cross-model comparison

| Model | Avg of scenario avg scores | Avg of scenario min scores | Avg of scenario max scores | Average runtime across all trials (s) | Total input tokens | Total output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `api-gpt-oss-120b` | 0.8174 | 0.7200 | 0.8681 | 4.77 | 661,876 | 37,373 |
| `api-gemma-4-26b` | 0.8924 | 0.6749 | 0.9750 | 26.20 | 741,010 | 73,134 |
| `gpt-5.4` | 0.8282 | 0.7017 | 0.8949 | 7.83 | 646,777 | 13,202 |
| `gpt-5.4-mini` | 0.8749 | 0.8449 | 0.8949 | 5.86 | 736,802 | 12,712 |
| `gpt-5.4-nano` | 0.8604 | 0.7682 | 0.8949 | 5.77 | 676,439 | 11,915 |
| `gemma4:e2b` | 0.8215 | 0.5458 | 0.9491 | 28.17 | 541,308 | 57,125 |
| `gemma4:e4b` | 0.6605 | 0.4067 | 0.8507 | 62.10 | 408,137 | 72,246 |
| `qwen3.5:2b` | 0.6673 | 0.4227 | 0.8412 | 172.17 | 969,285 | 107,472 |
| `qwen3.5:4b` | 0.6136 | 0.3354 | 0.8314 | 169.17 | 787,448 | 76,999 |

Note: the three GPT-family runs have the same `Avg of scenario max scores`. We checked the corresponding trial logs and found that, in scenarios asking for an exact number of papers, these models often called `search_arxiv` with a larger `max_results` value and then selected the requested number of papers afterward. This behavior is practically reasonable, but it differs from the original validation design, which expects the search call itself to request exactly the target count.
