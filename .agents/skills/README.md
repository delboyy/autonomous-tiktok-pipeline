# Skill Loading Notes

This repository keeps `.agents/skills/*` as file entries (symlinks to each upstream `SKILL.md`), not directory entries.

Why:
- Some agent runtimes load skills by calling `readFile()` directly on each entry in `.agents/skills`.
- If an entry points to a directory, those runtimes fail with:
  `EISDIR: illegal operation on a directory, read`.

Current convention:
- `.agents/skills/paperclip` -> `<...>/skills/paperclip/SKILL.md`
- `.agents/skills/paperclip-create-agent` -> `<...>/skills/paperclip-create-agent/SKILL.md`
- `.agents/skills/paperclip-create-plugin` -> `<...>/skills/paperclip-create-plugin/SKILL.md`

## Localhost WebFetch Permission

If a skill uses WebFetch against a local Paperclip server, the agent runtime must explicitly allow localhost outbound fetches.

Required allowlist targets:
- `http://localhost:3000/*`
- `http://127.0.0.1:3000/*`

Without this permission, requests like `http://localhost:3000/api/tasks...` will be blocked by runtime policy even when the server is running.
