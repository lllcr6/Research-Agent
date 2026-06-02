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
