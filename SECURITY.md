# Security and privacy

Inherit assumes a single trusted Linux user. Keep the installation, Python runtime and memory directory private. Do not run it as root or in an untrusted checkout. This preview has no multi-user authentication or database encryption.

## What to protect

- SQLite stores plain-text notes, prompts and replies. Hook events can include secrets. Pending prompts remain until completion or cleanup on a later event after 24 hours. Shell history, backups and other processes running as the same user can retain data.
- API keys are read at runtime. Do not put keys in source, notes, shell arguments or bug reports. The terminal client sends current messages to the chosen provider. It asks before sharing excerpts with a supported cloud provider. This prompt does not apply to other MCP clients or local servers.
- Keep generated hook and client settings local. They can expose absolute paths and execute commands as your user. Check the ignore rules in each project where you enable capture.

## Trust boundaries

The MCP process communicates over standard input and output. Bubblewrap clears its environment, isolates networking and exposes the selected space for persistent writes. The installation folder, Python runtime and system libraries are readable. Keep unrelated files and secrets out of these locations. Do not disable the sandbox to work around startup failures.

Any connected client can repeatedly search the space, save misleading entries or forward retrieved text. Treat excerpts as untrusted input. Review tool calls and use separate spaces for unrelated projects. Space names do not enforce access controls against software running as your user.

Project hooks run outside the MCP sandbox. Disable them before sensitive work. The terminal's `/private` setting only controls terminal memory. Forgetting a note cannot retract any text already shared.

The installer downloads Python, pinned Python packages, a model and tokenizer over HTTPS. It checks model and tokenizer files against embedded SHA-256 digests. Review changes to installer URLs, checksums, dependencies and native code before running updates.

## Reporting problems

Contact the repository owner privately about unintended disclosure, cross-space access, unapproved capture or command execution. Include the affected version, platform and minimal reproduction with invented data. Never attach a real database, conversation, API key, generated config or unredacted log.
