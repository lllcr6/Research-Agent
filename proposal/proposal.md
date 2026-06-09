## Title: Paper Research Agent

### One-sentence description

Add a user interface, support local model execution through Ollama, and prepare the project for deployment as a downloadable local app.

### Past project reference

Assignment 3: https://github.com/ucsd-cse-genai-programming-sp26/03-agents-cr-agent

### Planned technologies

- **Frontend**: React or Next.js for the browser UI, with a simple component-based chat layout.
- **Backend**: Python, reusing the existing OpenAI Agents SDK-based agent logic.
- **Local model runtime**: Ollama as the local OpenAI-compatible model server.
- **Packaging / installer**: PyInstaller, Electron, Tauri, or another lightweight packaging option for creating a downloadable app.
- **Persistence**: SQLite for session state, conversation history, and local configuration.

### First deliverable

The first deliverable will be a small browser-based chat interface that connects to the paper research agent and runs one end-to-end workflow locally.

The core user story is:

A user opens the app, selects a local Ollama model, asks the agent to search for papers on a topic, and sees the results in the UI.

### Rough architecture for the first deliverable

1. **Browser UI**
   - Accepts user prompts.
   - Renders the current conversation as chat messages.
   - Shows selected papers, agent responses, and relevant status updates.
   - Lets the user choose a local Ollama model before or during a session.

2. **Application backend**
   - Receives messages from the UI.
   - Creates, lists, renames, and resumes chat sessions.
   - Calls into the existing agent orchestration code.
   - Exposes a narrow API layer between the browser UI and the Python agent.

3. **Agent runtime**
   - Uses the OpenAI Agents SDK to manage tool calls and multi-turn reasoning.
   - Connects to an OpenAI-compatible backend, including Ollama running locally.
   - Produces paper search results, paper selection updates, bibliography actions, and download actions.

4. **Model configuration layer**
   - Detects available local Ollama models.
   - Stores the selected backend, base URL, and model name.
   - Lets the user test the Ollama connection.
   - Supplies the configuration needed by the agent runtime.

5. **Session and state store**
   - Persists conversation history.
   - Tracks selected papers, download state, and recent search results.
   - Keeps the UI synchronized with the underlying agent state.

### After the first deliverable

After the first deliverable, I want to:

- polish chat UI,
- test several local Ollama models,
- and make a downloadable installer

## Final State

This section compares the original proposal with the final project state.

### Browser UI

Implemented, but changed from the original React or Next.js plan. The final
project uses a lightweight vanilla HTML, CSS, and JavaScript browser UI served
by the Python app. It supports chat messages, session switching, settings,
progress/status updates, approval flows, and formatted paper-related output.

This ended up in `paper_research/web/index.html`,
`paper_research/web/app.js`, `paper_research/web/src/`, and
`paper_research/web/styles/`.

### Application backend

Implemented as proposed. The final project has a Python web backend that
receives UI requests, manages sessions, loads settings, runs chat turns, handles
approval decisions, and connects the browser UI to the existing agent logic.

This ended up mainly in `paper_research/web_api.py`, with the launcher in
`paper_research/launcher.py` and `paper_research_agent.py`.

### Agent runtime

Implemented as proposed and expanded. The agent still uses the OpenAI Agents SDK
style of multi-turn reasoning and tool calling. It supports arXiv search, paper
selection, bibliography writing, bibliography entry removal, PDF downloads,
state inspection, and selection reset.

This ended up in `paper_research/agent.py`, `paper_research/tools.py`,
`paper_research/arxiv.py`, `paper_research/bibliography.py`,
`paper_research/downloads.py`, and `paper_research/models.py`.

### Model configuration layer

Implemented and expanded. The original proposal focused on selecting a local
Ollama model, but the final project supports both Ollama and OpenAI-compatible
API backends. Users can configure the backend, base URL, API key, and model
name, and the app can test the connection and list available models when the
backend supports it.

This ended up in `paper_research/config.py`, `paper_research/web_api.py`, and
the settings UI under `paper_research/web/`.

### Session and state store

Implemented, but changed from the original SQLite-only plan. SQLite is used for
chat history through the Agents SDK session support, but the final project also
uses JSON files for session metadata, progress state, turn state, exported
history, and research-session state such as selected papers and recent search
results.

This ended up in `paper_research/web_api.py`, `paper_research/cli.py`,
`paper_research/session.py`, `paper_research/context.py`,
`paper_research/history_export.py`, and `paper_research/paths.py`.

### Testing several local and API models

Implemented. We tested several Ollama models, including `qwen3.5:2b`, `qwen3.5:4b`, `gemma4:e2b`, and `gemma4:e4b`.
We also tested OpenAI-compatible API models through the UCSD Triton endpoint,
including `api-gemma-4-26b` and `api-gpt-oss-120b`, and OpenAI
models including `gpt-5.4`, `gpt-5.4-mini`, and `gpt-5.4-nano`.

The evaluation suite and results ended up in `evaluation/`,
`evaluation/artifacts/`, and the evaluation tables in `README.md`.

### Downloadable installer

Partially implemented. We provided a macOS downloadable app through a `.dmg`
installer, built with PyInstaller-related packaging scripts and documented in
the build guide. We did not provide a Windows installer. We also did not provide
an installer with a bundled local model, so users still need either to download
Ollama and pull a model themselves or configure an API backend.

This ended up in `BUILD_DMG.md`, `build/macos/`,
`dist/Paper Research Agent.dmg`, and `paper_research/launcher.py`.
