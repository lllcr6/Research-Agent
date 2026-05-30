# Live Demo / Install Guide

This document explains the quickest ways to install and launch the Paper Research Agent demo on macOS and Windows.

## macOS

### Option 1: Download and run the `.dmg` installer

This is the easiest way to try the app on macOS.

1. Download the latest DMG from the project release build or from `dist/Paper Research Agent.dmg` in this repo.
2. Open the DMG file.
3. Drag `Paper Research Agent.app` into `Applications`.
4. Launch `Paper Research Agent` from `Applications`.
5. When the app opens, it will launch the browser UI automatically.
6. Open `Settings` in the app and choose your backend:
   - `Ollama` for local models
   - `LLM API` for an OpenAI-compatible endpoint
7. Click `Save Settings`.
8. Click `New Chat` to start using the demo.

### Option 2: Download/clone the repo and run from source

Use this option if you want to run the app directly from the repository.

1. Clone or download the repository.
2. Open a terminal in the repository root.
3. Install the Python dependencies:

```bash
python3 -m pip install -r requirements.txt
```

4. Start the browser UI from source:

```bash
python3 paper_research_agent.py --web --host 127.0.0.1 --port 8000
```

5. Open the local URL printed in the terminal if your browser does not open automatically.
6. Open `Settings`, choose your backend, and click `Save Settings`.

## Windows

### Download/clone the repo and run from source

Windows users can run the demo directly from source.

1. Download or clone the repository.
2. Open PowerShell or Command Prompt in the repository root.
3. Create and activate a virtual environment if you want an isolated setup.

PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Command Prompt:

```bat
py -3 -m venv .venv
.\.venv\Scripts\activate.bat
```

4. Install the Python dependencies:

```powershell
py -3 -m pip install -r requirements.txt
```

5. Start the browser UI:

```powershell
py -3 paper_research_agent.py --web --host 127.0.0.1 --port 8000
```

6. Copy the local URL shown in the terminal into your browser if it does not open automatically.
7. Open `Settings`, choose your backend, and click `Save Settings`.

## Using Ollama For Local Models

If you want the app to use a local model instead of a remote API, set up Ollama first.

1. Download and install [Ollama](https://ollama.com/).
2. Start Ollama if it is not already running.
3. Pull at least one model, for example:

```bash
ollama pull qwen3.5:2b
```

4. Launch Paper Research Agent.
5. Open `Settings`.
6. Select `Ollama` as the backend.
7. In the `Ollama` tab, confirm the base URL and choose the model you pulled.
8. Click `Save Settings`.

If you change models later, pull the new model in Ollama first, then return to `Settings` and pick it from the `Ollama model name` dropdown.


