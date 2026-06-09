- **Rosario: make setup clearer for non-technical users.**
  - Feedback: The setup and demo instructions needed to be easier to follow for
    users without a technical background.
  - Response: We rewrote the demo guide into a more linear, step-by-step flow.
    The updated guide separates launch options, model setup options, Settings
    configuration, chat usage, path selection, and common troubleshooting.
    The updated guide is in
    `DEMO.md`. `README.md` now links to `DEMO.md` from both `Setup` and
    `How To Run` so users can find the detailed instructions.

- **Phuoc: test more Ollama models.**
  - Feedback: Phuoc ran `qwen3.5:2b` and saw the agent hit
    `"Max turns (10) exceeded"` while using the `search_arxiv` tool. His initial
    concern was that `qwen3.5:2b` might not be strong enough for reliable tool
    use and recommended us to test more Ollama models.
  - Response: We investigated the failure and found that the root cause was not
    only model quality. The arXiv API could return rate-limit or timeout-related
    server errors, such as HTTP 429, but the agent was not clearly seeing and
    communicating that tool failure to the user. We updated the arXiv request
    path to call `response.raise_for_status()`, including after the final retry
    for 429 responses, so the Agents SDK default tool error handling can expose
    the server error to the agent. This lets the assistant explain that the
    problem is with the arXiv service or rate limiting rather than silently
    looping until the max-turn limit. The error-handling change is in
    `paper_research/arxiv.py`, especially `fetch_arxiv_feed`. We also ran more
    model evaluations, including Ollama models such as `gemma4:e2b`,
    `qwen3.5:2b`, `qwen3.5:4b`, and `gemma4:e4b`. The results are summarized in
    `README.md` and stored under `evaluation/artifacts/`.

- **Staff: make it easier for users to get started.**
  - Feedback: Make it easier for users to get started (either by pre-configuring
    an ollama model, or even by letting them use a hosted OpenAI model and
    prompting for their own API key).
  - Response: We chose to support hosted OpenAI-compatible API usage instead of
    bundling or pre-configuring an Ollama model. Bundling a local model would
    make the installer much larger, and users may prefer different local models
    depending on their hardware. The app now supports both Ollama and an
    `LLM API` backend where users can enter an API base URL, API key, and model
    name. The Settings UI can also test the connection and list available models
    when the endpoint supports model listing. Hosted
    OpenAI-compatible API support is implemented in `paper_research/config.py`,
    `paper_research/web_api.py`, and the Settings UI in `paper_research/web/`.
    We did not implement a bundled or preconfigured Ollama model. The demo
    guide now explains both local Ollama setup and API-key setup in `DEMO.md`.

