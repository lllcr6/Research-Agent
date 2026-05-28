# DESIGN

## 1. Use a Web UI instead of making the command line the main user interface

A major design decision was to make the project easier to use by adding a web UI. The command-line version was useful for development, but it was not friendly for normal users. I decided that the main user experience should be a local browser UI. In this design, I interact with the assistant through a chat panel. I can create and switch sessions from a sidebar, edit settings through a settings modal, see model and backend status, approve gated tool calls, and view progress while the assistant is working. This design choice came from me and refined the UI through feedback. The coding agent implemented the web interface and also adjusted the design in response to my feedback.

## 2. Package the project as a macOS DMG for easier installation

Another design decision was to make the project downloadable and installable instead of requiring users to run it from a source checkout. Even with a web UI, the app would still be inconvenient if users had to clone the repository, create a Python environment, install dependencies, and remember launch commands. I wanted the project to feel closer to a normal desktop app. I decided that the installable macOS version should produce a `.dmg` file. The expected user experience is that a user downloads the DMG, opens it, installs or launches the app like a normal macOS application, and then uses the local browser UI. This is clearer than only producing a Python wheel or a raw PyInstaller output folder. This design direction came from me and the coding agent implemented the installer-related work.

## 3. Support both local Ollama models and cloud LLM APIs

The final major design choice was to support more than one model backend. I wanted the app to work well with local Ollama models, because local inference is useful for privacy, cost control, and offline-friendly workflows. However, I did not want the app to be strictly local-only. Cloud or OpenAI-compatible APIs are still useful when a user wants a stronger model, already has API access, or needs better performance. This design choice came from me. The coding agent implemented the backend and UI support for this model selection design. 