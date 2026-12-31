# Provenance

- Source: https://github.com/pbakaus/impeccable, directory `plugin/skills/impeccable/`
- Version: skill 4.13.21 (tag `skill-v4.13.21`, commit `2160106898cabc7f9ba307d0dc02f1facd055cd2`)
- Engine version named by `scripts/VERSION`: 0.1.56
- Copied: 2026-12-31
- License: Apache-2.0 ([`LICENSE.txt`](LICENSE.txt), from the upstream repository root).
  Upstream also lists third-party notices; see
  [`THIRD_PARTY_NOTICES.md`](../../../THIRD_PARTY_NOTICES.md) in the repository root.

## Local changes

None to any file, except one omission: `scripts/data/` (a 1.1 MB optional font catalog,
`font-index.json`) is not vendored. The engine treats the catalog as optional and falls back
to its own shortlist, and the factory policy rejects any `data/` folder.

The copy was verified file by file against the upstream tag, and against the plugin
installed from it.

## What is not here, and why

- **Hooks** (`hooks/hooks.json`). Upstream runs `scripts/impeccable hook` on session start,
  after every edit and on stop. Nothing may run automatically in this repository, so the
  hooks are not installed, and `reference/hooks.md` describes a feature that is off here.
- **Plugin agents** (`agents/*.md`). They are optional subagents that the skill spawns for
  finish review, motion review and similar steps. When a harness has no such agent, the skill
  reads the inline fallbacks in `reference/degraded/`.
- **The engine binary.** Never commit it. `scripts/impeccable` needs it only for verbs such as
  `context` and `shot`; the skill also works from its reference files alone.

## What runs, and who may run it

`scripts/impeccable` (and `impeccable.cmd` on Windows) is a launcher for a native engine
binary. When none is installed, it downloads the one for the platform from
`https://github.com/pbakaus/impeccable/releases/download/` and refuses it unless its sha256 matches
`scripts/engine-checksums.txt`. It then caches it under `~/.impeccable/`, and its Codex hook
offer may also write there. The `live` command serves `live-browser*.js` and
`modern-screenshot.umd.js` from a localhost server into a page; these scripts talk only to
that server.

Factory agents and CI never run `scripts/impeccable`. A person may run it on their own
machine, on a copy of the app with synthetic data. Anything it writes goes to `.impeccable/`
or `~/.impeccable/`.

## Update

1. Clone upstream and check out the new `skill-v<version>` tag.
2. Replace this folder with `plugin/skills/impeccable/`, minus `scripts/data/`, and copy the
   root `LICENSE` to `LICENSE.txt`.
3. Re-read `scripts/impeccable`, `scripts/engine-checksums.txt`, the upstream `NOTICE.md`
   and any new files that run code.
4. Update this file and `THIRD_PARTY_NOTICES.md`, and open a Tier 2 pull request.
