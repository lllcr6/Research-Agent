# Assignment 3: Agents

This repo contains a Triton-backed paper research agent built with the OpenAI
Agents SDK. It can search arXiv, filter papers, write BibTeX entries,
optionally download PDFs, and keep state across follow-up turns within an
explicit session.

## Files

- `paper_research_agent.py`: thin command-line launcher.
- `paper_research/`: package with the agent, tools, and helpers.
- `tritonai_example.py`: minimal Triton/OpenAI client example.
- `PLAN.md`: implementation status and remaining work.
- `requirements.txt`: runtime dependencies.

## Setup

1. Create and activate a Python environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Set your Triton API key:

```bash
export TRITON_API_KEY="your-key-here"
```

If you prefer a `.env` file, add:

```bash
TRITON_API_KEY=your-key-here
```

Optional environment variable:

- `TRITON_BASE_URL`: override the Triton API base URL. The default is
  `https://tritonai-api.ucsd.edu/v1`.
- `TRITON_MODEL`: override the default model name. The default is
  `api-llama-4-scout`.

## Run

### Interactive mode

Start a conversational session and keep refining the search:

```bash
python paper_research_agent.py --interactive
```

By default, each run starts a fresh session and prints a generated session ID
in the interactive banner. To resume a previous session, pass the same
`--session-id` value:

```bash
python paper_research_agent.py --interactive --session-id my-session
```

Useful interactive commands:

- `:state` shows the current session ID, selected papers, and output paths.
- `:reset` clears the selected-paper list.
- `:quit` or `:exit` leaves the session.

### One-shot mode

Send a single request from the command line:

```bash
python paper_research_agent.py "Find 5 recent arXiv papers on diffusion models"
```

### Writing a bibliography

Choose an output file and let the agent append BibTeX entries there:

```bash
python paper_research_agent.py \
  --bibliography refs.bib \
  "Find 5 papers on transformer interpretability and save them"
```

### Downloading PDFs

Enable automatic PDF download when the bibliography is written:

```bash
python paper_research_agent.py \
  --bibliography refs.bib \
  --download-pdfs \
  "Find 3 papers on graph neural networks from 2024 and save them"
```

You can also set a custom PDF directory:

```bash
python paper_research_agent.py \
  --bibliography refs.bib \
  --pdf-dir downloads/pdfs \
  --download-pdfs \
  "Find 3 recent papers on alignment"
```

## State and Outputs

- Session state is saved under `./agent_sessions/<session-id>.json`.
- Conversation history is saved under `./agent_sessions/<session-id>.sqlite`
  unless you override it with `--history-db`.
- Use `--session-id` to resume an existing session. If you omit it, the agent
  creates a fresh session automatically.
- The interactive startup banner prints the active session ID so you can refer
  back to it later.
- BibTeX entries are written to the path you pass with `--bibliography` or
  set during the conversation.
- PDF downloads go into the directory specified by `--pdf-dir`, or into a
  `pdfs/` folder next to the bibliography file when no explicit PDF directory
  is set.
- Writing the bibliography is gated and will pause for approval before the file is modified.

## Notes

- The arXiv search uses the public arXiv API, so network access is required.
- The bibliography writer skips duplicate arXiv IDs when appending to an
  existing file.
- Session state and conversation history are both scoped to the session ID so
  follow-up turns only reuse state when you explicitly choose to continue the
  same session.
- Evaluation tooling is not implemented yet; see `PLAN.md` for the remaining
  work.
