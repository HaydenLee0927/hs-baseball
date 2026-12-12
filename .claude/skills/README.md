# Agent skills

Copied unchanged from [gamedev-skills/awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills) at commit `38c4a02` (Apache-2.0, see LICENSE and NOTICE). Claude Code loads skills in `.claude/skills/` automatically when working in this repo.

| Skill | Why it fits this project |
|---|---|
| prototype-fast | Test one mechanic (e.g. training loop) with a throwaway build and a keep/kill call |
| game-docs | Keep a one-page GDD and feature notes in sync with the sim code (`scripts/check_docs.py` is a read-only, stdlib-only checker) |
| save-systems | Versioned, crash-safe JSON saves for long multi-season runs (has Python migration patterns) |
| game-ui-ux | Menu and management-screen layout rules for the UI layer, web or Godot |

`karpathy-guidelines/` is from a different source: [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) at commit `2c60614` (MIT), copied unchanged. The same four rules (think before coding, simplicity first, surgical changes, goal-driven execution) are also in the root `CLAUDE.md`, so they apply to every session in this repo, not only when the skill triggers.

To update: re-copy the folder from upstream and review the diff before committing.

More skills (all 79 + router) are stored, not loaded, in [`gamedev-skills/`](../../gamedev-skills/README.md). Copy one here to activate it.
