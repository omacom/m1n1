# Omacom carry workflow (`omacom/m1n1`)

This repository is Omacom's Apple Silicon bootloader (Aura Stage 2) carry fork of [`aurora-silicon/aura`](https://github.com/aurora-silicon/aura). Upstream `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.github/copilot-instructions.md`, `.github/aurora/`, and `.github/workflows/aurora-agent-policy.yml` stay untouched so upstream syncs remain conflict-free and upstream-first PRs satisfy Aurora Silicon's byte-identical policy guard.

For the wider Apple Silicon Omarchy repository map, see [`omacom/omarchy-mac-pkgs` CONTRIBUTING.md](https://github.com/omacom/omarchy-mac-pkgs/blob/main/CONTRIBUTING.md).

## Branch, carry & Stage 1 / Stage 2 model

| Role | Branch / file | Purpose |
| --- | --- | --- |
| Upstream PR target | `aurora-silicon/aura` (`main`) | Always open Aura bootloader PRs upstream here first. |
| Upstream intake | `aurora-silicon/aura` (`release/v1.0.0b21.x`) | Frozen Aura Stage 2 release series tracked in `[upstream]` of `carry.toml`. |
| Omacom integration branch | `omacom/m1n1` (`integration/aurora-7.3`) | Active carry branch. Holds Omacom-only commits (not entries in `carry.toml`) plus `carry.toml` listing upstream-pending carries. |
| Generated carry output | `omacom/m1n1` (versioned Stage 2 carry branches like `carry/edgeB8-7.3`) | Built mechanically from `integration/aurora-7.3` (minus `carry.toml`) plus every `[[carry]]` entry in order. |
| Downstream package pin | `omacom/omarchy-pkgs` (`master`: `pkgbuilds/aura/PKGBUILD`) | Pins Stage 2 to an immutable tagged release carry commit (e.g. `carry/edgeB8-7.3` / tag `aura-1.0.0b21.3-1`); **Stage 1 is pinned separately** to frozen upstream `v1.0.0b21` (`4dbe902be7f3`) in `pkgbuilds/aura/PKGBUILD`. |

## Adding a carry entry

1. **Open the upstream PR first** against `aurora-silicon/aura` (`main`) following the [Aurora Silicon rulebook](https://github.com/aurora-silicon/agent-guidelines/blob/main/AGENTS.md).
2. **Tag the reviewed commit** on `omacom/m1n1` — note `tag_prefix = "aura-"` in `[inputs]` of `carry.toml`:
   - Upstream PR carry (`aurora-silicon/aura#<N>`): push an annotated tag `refs/tags/carry-input/aura-<N>-<sha12>` pointing to the full reviewed commit SHA.
   - Omacom-only temporary carry with no upstream PR yet: push `refs/tags/carry-input/ours-<sha12>` and record `upstream = "..."` explaining where it is headed and what blocks upstreaming.
3. **Add a `[[carry]]` entry in `carry.toml`** on `integration/aurora-7.3`:
   - Required fields: `pr = "aurora-silicon/aura#<N>"` (or `ours = "..."`), `commit = "<full-40-char-sha>"`, and `why = "..."` (what `edge` loses without it).
   - Optional fields (field reference in `omacom/linux-aurora`'s `carry.toml`): `deps`, `after`, `commits`, `merge = true`, `note`, `closed_ok`.
4. **Verify clean application** and Stage 2 size limits (`esp-stage2-size.yml` / `stage1-size.yml`) before opening the `carry.toml` PR against `integration/aurora-7.3`.
5. **Retirement**: once the upstream PR merges and reaches the tracked release intake, the next sync retires its `[[carry]]` entry.

## PR & commit conventions

- Target `integration/aurora-7.3` for active Aura 7.3 carry PRs (legacy `integration/aurora` holds older m1n1 history).
- Sign off every non-merge commit with DCO (`git commit -s` → `Signed-off-by: Name <email>`), required by `.github/workflows/pr-text.yml`.
- Include explicit `Tested:` and `Risk:` lines (stating `one-way` or `two-way` plus affected Macs) in every PR description, as checked by `.github/workflows/pr-text.yml`.
- Omit AI attribution (AI Co-Authored-By trailers, "Generated with" banners, and AI model names) from commits, PR titles/descriptions, code, and docs; human authorship and human `Signed-off-by:` / `Co-authored-by:` trailers are allowed.
