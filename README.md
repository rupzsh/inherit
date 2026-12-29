# Inherit

Save a project decision on your computer. Find it again in a fresh chat, even if you switch AI tools.

Inherit is a **Linux preview** for one person. Search works offline after setup and needs no API key. Connect an existing AI app through the Model Context Protocol (MCP), or use the terminal directly.

## Install

### 1. Install prerequisites

You need Git, Bash, [uv](https://docs.astral.sh/uv/getting-started/installation/), a C++17 compiler, curl, coreutils and bubblewrap. On Debian or Ubuntu, install uv separately and run `sudo apt install git g++ curl coreutils bubblewrap`. On Arch Linux, run `sudo pacman -S --needed git uv gcc curl coreutils bubblewrap`.

### 2. Install Inherit

Clone the public repository and run the installer from its folder.

```bash
git clone https://github.com/rupzsh/inherit.git
cd inherit
bash install.sh
```

An internet connection is required for setup. The installer downloads Python 3.12, pinned dependencies, a search model and a tokenizer, then compiles the search library. Look for **Local storage and search passed**. You can rerun the installer after a failed download. Keep this folder in place once you connect an app.

## Try a local search

```bash
./memory remember "The first release is called Cedar." --space demo
./memory recall "release name" --space demo
```

Expected result: a saved note containing “The first release is called Cedar.” A space groups related memories. Use a different space for each project. If you leave out `--space`, Inherit uses `default`.

## Connect your AI app

1. Run `./memory config --space demo`. This prints setup options without changing your settings.
2. **Codex or Claude Code** — run the matching command it prints. **Cursor or another stdio MCP client** — merge the printed entry into your existing `mcpServers` settings.
3. Restart the app. In a fresh chat, ask “Use Inherit recall to find the first release name in the demo space.”

The `remember` tool saves a note. The `recall` tool returns relevant excerpts. MCP alone does not automatically capture conversations. The MCP launcher requires bubblewrap and working unprivileged user namespaces. If your system blocks them, you can still run the terminal commands above.

**Privacy:** Any client connected to a space can read and write memories there. Your AI app may send recalled text to its provider. Choose a trusted client and review its tool permissions.

## Optional automatic capture

For one trusted project, replace the path below and choose `codex`, `claude` or `cursor`.

```bash
./memory hooks codex /path/to/project --space demo --enable
```

Restart the app, review its hook permissions and send a harmless test message from the project root. Check `./memory list --space demo`. In Codex, review both hooks with `/hooks`.

Hooks save new prompts and completed replies in plain text. They do not import past chats. Interrupted or overlapping turns can be missed. Cursor requires a single workspace root. Keep generated hook files out of Git.

| App | Project file |
| --- | --- |
| Codex | `.codex/hooks.json` |
| Claude Code | `.claude/settings.local.json` |
| Cursor | `.cursor/hooks.json` |

If the file already exists, omit `--enable` to print the settings and merge them yourself. To stop capture, replace `--enable` with `--disable` and restart. For a manually merged file, remove only the two capture commands. Disabling hooks leaves saved memories in place.

## Optional terminal chat

Run `./memory` and choose OpenAI, Anthropic, Gemini, Ollama or a local OpenAI-compatible server. Supply a model available from that provider. For example, if you already have the model in Ollama, run `./memory chat ollama qwen3:4b --space demo`.

Cloud chat requires a provider key and may incur charges. The current message goes to the provider. You can review retrieved excerpts before sharing them with a cloud provider. Local servers receive retrieved excerpts automatically and may forward them elsewhere. Successful chats save automatically. Type `/private` to toggle memory for this terminal session or `/quit` to exit. The toggle does not affect coding app hooks.

## Manage your data

```bash
./memory list --space demo
./memory forget 1 --space demo
```

Check the ID before deleting. Each ID represents one note or exchange. Other copies, backups and provider records are unaffected. Data lives in **unencrypted SQLite** under `~/.local/share/memory-connector/<space>/` by default. Keep secrets out of memory. See [Security and privacy](SECURITY.md).

## How search works

Inherit combines BM25 keyword search in C++ with local [Model2Vec embeddings](https://huggingface.co/minishlab/potion-base-8M). It ranks saved exchanges and selects excerpts within a 950-token budget. The in-memory index rebuilds after changes. This preview targets small personal histories. Recall can miss details or return unrelated material.

## Verify your installation

```bash
./memory doctor
.venv/bin/python -B -m unittest -v
```

These checks use synthetic data and require no provider key. The integration tests start a sandboxed MCP server and simulate hook events. They do not exercise live AI apps or cloud accounts.

## Troubleshooting

- **Command not found during install:** Install the named prerequisite and rerun `bash install.sh`.
- **Download interrupted:** Rerun the installer. Verified model files are reused.
- **MCP does not start:** Run `./memory doctor` and check the app’s logs. The terminal search commands can still be used if the system cannot run the MCP launcher.
- **No results in a new chat:** Check that both app configurations use the same space and ask the app to call `recall`.
