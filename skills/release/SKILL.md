---
name: release
description: Release the current project — version bump, changelog update, commit, tag, push, and release assets on a GitHub release for projects that publish them. Detects the project language (Python, Swift, C/C++ firmware, or generic manifest) and applies the language-specific concerns inline; one shared procedure for everything else. Given no release type, it picks one from what the release contains — minor for a new feature or a large change, patch otherwise — and asks the user to confirm a minor before releasing it.
argument-hint: "[major|minor|patch]"
allowed-tools:
  - Read
  - Edit
  - Bash
  - AskUserQuestion
user-invocable: true
disable-model-invocation: true
---

# Release Skill

One skill for releasing any project. The core procedure is shared; everything language-specific — where the version lives, extra pre-commit steps, changelog policy, release assets — is defined in the **Language sections** at the bottom. Detect the language first, then run the core procedure using that section's rules.

## Step 1 — Detect the language

Inspect the repository root. First matching row top-down wins:

| Language | Markers (repo root) |
|----------|---------------------|
| **Python** | `pyproject.toml`, `setup.py`, `setup.cfg`, `requirements.txt`, or `uv.lock` |
| **Swift** | `Package.swift`, or a `*.xcodeproj` / `*.xcworkspace` directory |
| **C/C++ firmware** | a `version.h` at the root or one directory below (e.g. `firmware/version.h`) holding a `"X.Y.Z"` version string |
| **Generic** | none of the above — any manifest listed in the Generic section |

## Step 2 — Read the current version

Read the version from the language section's **version source**. Validate it matches `^\d+\.\d+\.\d+$` (language sections may define normalisations, e.g. Swift's `X.Y` → `X.Y.0`). If it doesn't validate (e.g. `0.1.0-rc.1`, `2024.05.26`, missing), stop, tell the user the actual value, and ask them to either normalise the source or release manually. Do **not** invent a base version.

## Step 3 — Choose the release type

Read `$ARGUMENTS`. The release type applies identically to every language.

- **Exactly `major`, `minor` or `patch`**: that is the release type. The user chose it, so skip the rest of this step — no assessment, no question.
- **Anything else** (empty or unrecognised): choose between `patch` and `minor` from what the release contains, as below. Never choose `major` — a breaking release is the user's call, made by typing `/release major`.

**Read what the release contains**: every commit since the last release, plus everything the release commit itself will carry (Step 8).

```bash
BASE=$(git describe --tags --abbrev=0 --match 'v[0-9]*' 2>/dev/null)
[ -n "$BASE" ] || { echo "no release tag"; exit 0; }
git log --format='%h %s%n%b' "$BASE"..HEAD   # commits since the last release
git diff --stat "$BASE" HEAD                  # their size, file by file
git diff --stat --cached                      # staged changes the release commit will carry
```

With no release tag there is no earlier release to compare against: the type is `patch`. Otherwise also read the `[Unreleased]` section of `CHANGELOG.md` when there is one, and open the diff of any file whose commit subject and stat line do not show what changed for a user.

**Choose `minor` when either holds:**

1. **A new feature.** The release gives the project's users something they did not have at the last release: a new command, endpoint, public function, screen, integration, or a comparable whole capability.
2. **A large change.** No single new feature, but the changes users can observe — fixes and refinements included — add up to more than about 500 changed lines in the files that carry the product's behaviour (source, templates, prompt or skill definitions).

**Otherwise `patch`.** That covers fixes; small refinements inside an existing feature (one more accepted value, a reworded message, an extra line in existing output); and everything users cannot observe — refactors, tests, documentation, dependency bumps, build and CI configuration, lockfiles, generated or vendored files — however many lines it touches. In doubt, `patch`.

**Confirm a minor.** When this step chose `minor`, ask the user once via `AskUserQuestion` before anything is changed: header `Release type`, question `<the reason, in one clause>. Release it as a minor, <current version> → <minor version>?`, and two options, versions computed as in Step 4:

- `Minor — v<minor version> (Recommended)`: the reason — the feature by name, or the size of the change.
- `Patch — v<patch version>`: release it as a patch instead.

The answer is the release type; an *Other* answer naming `major`, `minor` or `patch` is taken as that type. If the question is dismissed or cannot be asked (a headless run), stop before changing anything and tell the user to re-run with the type spelled out, `/release minor` or `/release patch`.

A `patch` choice asks nothing. Either way, keep the reason for the Step 11 report.

## Step 4 — Compute the new version

Semantic versioning, applied to the release type from Step 3:

- `major`: bump first segment, zero the rest. `1.4.2` → `2.0.0`.
- `minor`: bump second segment, zero the third. `1.4.2` → `1.5.0`.
- `patch`: bump third segment only. `1.4.2` → `1.4.3`.

## Step 5 — Update the version source(s)

Update every version location the language section lists, keeping them in sync. Use `Edit` to change only the version values — do not rewrite files or reformat unrelated content.

## Step 6 — Update CHANGELOG.md

If `CHANGELOG.md` exists, update it in Keep a Changelog format:

- Move items from the `[Unreleased]` section into a new `## [X.Y.Z] - YYYY-MM-DD` section (today's date).
- Recreate an empty `[Unreleased]` section header above it.

If `CHANGELOG.md` does not exist, follow the language section's changelog policy. The default policy is to skip the changelog and mention that in the report.

## Step 7 — Extra pre-commit steps

Run any **extra pre-commit steps** the language section defines (e.g. lockfile refresh). These must complete before staging.

## Step 8 — Stage and commit

Stage **only** the files this release touched (version sources, changelog, lockfiles refreshed in Step 7), plus anything the user had already staged before the skill ran (those are deliberate inclusions). Never `git add -A` and never auto-stage other modified or untracked files.

```bash
git add <touched files>
git commit -m "Release vX.Y.Z"
```

Never use attribution in commit messages.

## Step 9 — Tag

Check for conflicts first: if the tag exists locally or on the remote (`git ls-remote --tags origin vX.Y.Z` returns a match), stop before tagging and surface the conflict. Do **not** force-overwrite an existing tag.

```bash
git tag vX.Y.Z
```

## Step 10 — Push

Push the current branch and the new tag:

```bash
git push
git push origin vX.Y.Z
```

Do not ask for confirmation — the user has standing authorisation for `/release` to run end-to-end (see Notes). If no remote is configured, skip the push and tell the user the local commit + tag are in place. If the push fails (auth, protected branch, etc.), surface the error verbatim and do **not** roll back the commit or tag — the user can finish the push manually.

**Release assets.** Only when the language section defines them, the tag is on the remote, and the repo already publishes GitHub releases: `gh release list --limit 1` prints one. Publishing is each project's choice, so without an earlier release build nothing, and say in the report that one `gh release create vX.Y.Z <assets>` opts the project in for every later release. Build them from the tag itself: in place when `git status --porcelain` prints nothing, since the working tree then is the tag; otherwise in a throwaway detached worktree, so uncommitted changes never reach a published binary:

```bash
WT=$(mktemp -d) && git worktree add --detach "$WT" vX.Y.Z
# build in "$WT", copy the assets out, then:
git worktree remove --force "$WT"
```

Then publish a GitHub release for the tag with the assets attached:

```bash
gh release create vX.Y.Z <assets> --title vX.Y.Z --generate-notes
```

When `gh release view vX.Y.Z` shows a release already exists, attach to it with `gh release upload vX.Y.Z <assets>` instead; never `--clobber` an asset already there. If the build fails, the remote is not on GitHub, or `gh` is missing or not signed in, skip the GitHub release, surface the error verbatim and keep the commit and tag.

## Step 11 — Report

```
✓ Released <project> vX.Y.Z on <branch> (<short-sha>)
  - <Major|Minor|Patch> release — <"requested", or Step 3's reason>
  - Updated <version source(s)>
  - Updated CHANGELOG.md            ← only if it was updated
  - Tag vX.Y.Z pushed               ← or "created locally (no remote)"
  - GitHub release vX.Y.Z with <assets>   ← only when the language section defines assets: published, or why not
```

---

## Language sections

Each section defines only its deltas from the core procedure: **version source(s)**, **extra pre-commit steps**, and (optionally) a **changelog policy**.

### Python

- **Version source(s)**: the static `version` under `[project]` in `pyproject.toml`, plus any dedicated version file (e.g. `src/version.py`, `<package>/__init__.py`) containing `__version__ = "X.Y.Z"`. Update **all** of them so they stay in sync. If `pyproject.toml` declares the version as `dynamic` (sourced from the version file), edit only the version file. If a version file carries a version-history comment, append a line for the new version.
- **Extra pre-commit steps**: if `uv.lock` exists at the repo root, run `uv lock`. uv pins the project's own version inside the lockfile, so a version bump without a matching `uv lock` leaves the lock stale.
- **Changelog policy**: update if present (core Step 6); if absent, skip and mention it in the report.

### Swift

- **Version source(s)**: every `MARKETING_VERSION = X.Y.Z` instance in the `*.xcodeproj/project.pbxproj` (there is typically one per build configuration — update them all). If the current value is `X.Y` format, treat it as `X.Y.0`.
- **Extra pre-commit steps**: none.
- **Changelog policy**: if `CHANGELOG.md` does not exist, create it in Keep a Changelog format with a brief summary of releases to date (derive from existing git tags/history), then add the new version section as in core Step 6.

### C/C++ firmware

Firmware projects (ESPHome components, Arduino, PlatformIO) that carry their version as a string constant in a header.

- **Version source(s)**: the `"X.Y.Z"` string literal on the line declaring the version in `version.h` (e.g. `static const char VERSION[] = "1.0.0";` or `#define FIRMWARE_VERSION "1.0.0"`). If more than one `version.h` matches, or one header holds more than one version string, stop and ask the user which is the source.
- **Extra pre-commit steps**: none.
- **Changelog policy**: update if present; if absent, skip and mention it in the report.
- **Release assets**: the over-the-air binary of an ESPHome config: a `*.yaml` beside `version.h` with a top-level `esphome:` block. Build it with the ESPHome version the config was last built with, from ESPHome's own record `esphome_version` in `<config dir>/.esphome/storage/<config>.yaml.json` (read it in the main working tree; a throwaway worktree has no `.esphome/`): `uvx esphome@X.Y.Z compile <config>.yaml`, or `uvx esphome compile <config>.yaml` when there is no record. The binary lands at `<config dir>/.esphome/build/<name>/.pioenvs/<name>/firmware.ota.bin`, `<name>` being `esphome: name:`; copy it to a temporary directory as `<name>-vX.Y.Z.ota.bin` and attach that. **Never publish a binary built from a config that uses `!secret` or sets a literal `password:` or `key:`**, counting files it pulls in with `!include` or `packages:`: the binary embeds those values. Skip the GitHub release and name the line that stopped it. Other build systems (PlatformIO, Arduino) define no assets: skip and say so in the report.

### Generic (fallback)

Applies when no language above matches — any repo with a recognised version manifest.

- **Version source(s)**: the first manifest that exists, in priority order:
  1. `.claude-plugin/plugin.json` — Claude Code plugin
  2. `package.json` — Node / JavaScript
  3. `Cargo.toml` — Rust
  4. `composer.json` — PHP
  5. `pubspec.yaml` — Dart / Flutter

  Read the `version` value (`jq -r .version` for JSON; the `[package]` table's `version = "..."` for `Cargo.toml`; the top-level `version:` for `pubspec.yaml`, stripping any `+build` suffix before parsing). If none of the manifests exist, stop with:

  > No version manifest found. Looked for: `.claude-plugin/plugin.json`, `package.json`, `Cargo.toml`, `composer.json`, `pubspec.yaml`. Add a language section to the release skill or release manually.

- **Extra pre-commit steps**: if the manifest is `package.json` and `package-lock.json` exists, run `npm install --package-lock-only` so the lockfile's own version field stays in sync.
- **Changelog policy**: update if present; if absent, skip and mention it in the report.

---

## Adding a language

Adding support for a new language means editing this file only — no new skill, no dispatch wiring:

1. Add a detection row to the Step 1 table (above the Generic row).
2. Add a language section defining its version source(s), extra pre-commit steps, and changelog policy.

If a language's procedure ever outgrows a section (e.g. a full store-submission flow), move that section's body to `references/<lang>.md` inside this skill's folder and `Read` it when that language is detected — still one skill, loaded on demand.

## Notes

- An explicit `/release` invocation is the user's authorisation for the skill to run end-to-end (no extra approval prompts mid-run) — but never release, tag, or push on the user's behalf without `/release` having been run.
- The one question a release may ask is Step 3's confirmation of a minor the skill chose itself. A type the user typed is never questioned, and neither is a patch.
