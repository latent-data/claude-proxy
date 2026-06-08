# claude-proxy

A small normalising proxy that sits between Claude Code and a vLLM instance, fixing compatibility issues introduced in Claude Code >= 2.1.154.

## Problem

Claude Code >= 2.1.154 sends non-standard roles (`ctx`, `msg`) and `system`-role entries inside the messages array when calling the Anthropic Messages API. vLLM's strict validation rejects these with a 422 error, since it only accepts `user` and `assistant` in the messages array, and requires `system` as a top-level field.

## What it does

- Maps unknown roles (`ctx`, `msg`, …) → `user`
- Extracts `system`-role messages from the messages array and promotes them to the top-level `system` field
- Passes everything else through unchanged, including streaming responses

## Usage

### Run without installing (recommended)

```bash
uvx --from git+https://github.com/latent-data/claude-proxy claude-proxy
```

### Install as a persistent tool

```bash
uv tool install git+https://github.com/latent-data/claude-proxy
claude-proxy
```

### Run from source

```bash
uv sync
python main.py
```

### Options

```
  --host HOST          Listen host (default: 0.0.0.0)
  --port PORT          Listen port (default: 8001)
  --upstream UPSTREAM  Upstream vLLM base URL (default: http://localhost:8000)
```

Point Claude Code at `http://localhost:8001` instead of `http://localhost:8000`.
