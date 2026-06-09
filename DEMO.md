# Live Demo / Install Guide

This guide walks through how to install, configure, and run Paper Research
Agent. Follow the steps in order. When a step has multiple options, choose the
one that matches your computer and how you want to run the model.

## Step 1: Choose How To Launch The App

### Option 1: macOS, Use The `.dmg` Installer

This is the easiest option for macOS users.

1. Download the latest `.dmg` file, or use `dist/Paper Research Agent.dmg` from
   this repository.
2. Double-click `Paper Research Agent.dmg`.
3. Drag `Paper Research Agent.app` into `Applications`.
4. Open `Applications`.
5. Double-click `Paper Research Agent`.
6. The app should open a local browser page automatically.

If macOS blocks the app or says it cannot be opened, the file may still have
macOS quarantine attributes. You can remove them from Terminal:

```bash
xattr -cr "/path/to/Paper Research Agent.dmg"
```

Replace `/path/to/Paper Research Agent.dmg` with the real path to the downloaded
file. Keep the quotation marks since the path contains spaces. Then open the `.dmg` again.

### Option 2: macOS, Run From Source

Use this option if you downloaded or cloned the repository instead of using the
installer.

1. Open Terminal.
2. Go to the project folder.

Example:

```bash
cd "/path/to/03-agents-cr-agent"
```

3. Install Python dependencies:

```bash
python3 -m pip install -r requirements.txt
```

4. Start the app:

```bash
python3 paper_research_agent.py --web --host 127.0.0.1 --port 8000
```

5. If the browser does not open automatically, copy the local URL printed in
   Terminal into your browser. It is usually:

```text
http://127.0.0.1:8000
```

### Option 3: Windows, Run From Source

There is no Windows installer for this project. Windows users can run the app
from source.

1. Download or clone the repository.
2. Open PowerShell in the project folder.
3. Create a virtual environment:

```powershell
py -3 -m venv .venv
```

4. Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

5. Install Python dependencies:

```powershell
py -3 -m pip install -r requirements.txt
```

6. Start the app:

```powershell
py -3 paper_research_agent.py --web --host 127.0.0.1 --port 8000
```

7. If the browser does not open automatically, copy the local URL printed in
   PowerShell into your browser. It is usually:

```text
http://127.0.0.1:8000
```

## Step 2: Choose How The App Should Run The Model

Paper Research Agent can use either a local Ollama model or an API model.

### Option 1: Use Ollama Locally

Choose this option if you want the model to run on your own computer.

1. Download Ollama from [https://ollama.com/download](https://ollama.com/download).
2. Install Ollama.
3. Open the Ollama app, or make sure Ollama is running in the background.
4. Open Terminal on macOS or PowerShell on Windows.
5. Pull a small model. Based on our README evaluation results, `gemma4:e2b`
   was the best-performing local Ollama model we tested:

```bash
ollama pull gemma4:e2b
```

You can also use a different Ollama model if you have already downloaded one,
but the rest of this guide uses `gemma4:e2b` as the example.

The default Ollama base URL used by the app is:

```text
http://localhost:11434/v1
```

### Option 2: Use An API Backend

Choose this option if you have an API key for an OpenAI-compatible endpoint.
This avoids downloading a local model.

For example, if you want to use OpenAI:

1. Go to [https://platform.openai.com/api-keys](https://platform.openai.com/api-keys).
2. Sign in to your OpenAI account.
3. Create a new API key.
4. Copy the key and keep it somewhere safe temporarily. You will paste it into
   the app in Step 3.

If you are using a different provider, such as our UCSD Triton endpoint, get the
API key from that provider instead. The base URL and model name are configured
inside the app in Step 3.

## Step 3: Configure Settings In The App

After the app opens in the browser, configure the model backend.

1. Click `Settings` in the left sidebar.
2. At the top of the Settings window, choose either `Ollama` or `LLM API`.

### Option 1: Settings For Ollama

![settings for ollama](ollama_setting.png)

1. Click the `Ollama` tab.
2. In `Ollama base URL`, enter:

```text
http://localhost:11434/v1
```

3. Click `Test Connection`.
4. If Ollama is running and you pulled a model, the app will detect local models
   automatically.
5. In `Ollama model name`, select the model you pulled, for example:

```text
gemma4:e2b
```

6. Click `Save Settings`.
7. The status should show that the connection is working.

If no model appears, check that Ollama is running and that you already ran:

```bash
ollama pull gemma4:e2b
```

Then click `Test Connection` again.

### Option 2: Settings For LLM API

![settings for LLM API](api_settings.png)

1. Click the `LLM API` tab.
2. In `API base URL`, enter your endpoint.

For OpenAI, the common URL is:

```text
https://api.openai.com/v1
```

For UCSD Triton, our school endpoint is:

```text
https://tritonai-api.ucsd.edu/v1
```

3. In `API key`, paste your API key.
4. Click `Test Connection`.
5. If the endpoint can list models, the app will show detected model suggestions
   under `Model name`.
6. Click one of the suggested models, or type the model name manually in
   `Model name`.
7. Example OpenAI model names include `gpt-5.4`, `gpt-5.4-mini`, and
   `gpt-5.4-nano`.
8. Example UCSD Triton model names include `api-llama-4-scout`,
   `api-gemma-4-26b`, and `api-gpt-oss-120b`, depending on what your account can
   access.
9. Click `Save Settings`.

If `Test Connection` fails, check:

- the `API base URL`,
- the `API key`,
- whether your account has access to the model you typed.

## Step 4: Start A Chat

1. Click `New Chat` in the left sidebar.
2. Type a research request in the message box. Start by asking the agent to
   find papers.

Example:

```text
Find three recent papers about retrieval augmented generation.
```

3. Click `Send`.
4. Wait for the agent to search arXiv and respond with paper results.
5. If you want to save BibTeX entries, click `Find Bib File`.
   - Choose an existing `.bib` file.
   - The app will insert the selected file path into the message box.
   - Add a short instruction before or after the path, then click `Send`.

Example:

```text
Save these selected papers to this bibliography file: /Users/me/Documents/references.bib
```

6. If you want to download PDFs, click `Find Folder`.
   - Choose the folder where PDFs should be saved.
   - The app will insert the selected folder path into the message box.
   - Add a short instruction before or after the path, then click `Send`.

Example:

```text
Download the PDFs for the selected papers to this folder: /Users/me/Documents/paper-pdfs
```

7. If the app asks for approval before changing a file, review the request and
   approve it only if the path and action look correct.
8. Continue the conversation if you want to refine the search.

Example follow-up:

```text
Add two more papers from 2024, then save them to the same bibliography file.
```

The agent needs an exact `.bib` file path before writing bibliography entries.
It also needs a target folder if you want PDFs saved somewhere specific. The
`Find Bib File` and `Find Folder` buttons help insert those paths so you do not
have to type them manually.

