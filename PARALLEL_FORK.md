# DazedTL Parallel Live Fork

Fork of [dazedanon/DazedTL](https://github.com/dazedanon/DazedTL) with parallel Live API translation enabled for both **Assistant-led** and **Guided (RPG Maker)** workflows while preserving intra-scene context and prompt caching.

## Changes over upstream

- **Assistant-led Live API** (`backend/dazedtl/translation/runner.py`, `worker.py`, `jobs.py`, `compatibility/translation.py`):
  - Translates independent scenes/files and pure UI requests in parallel (default **6 workers** on remote APIs such as OpenCode Go; automatically **1** on local servers such as LM Studio).
  - Keeps split scenes strictly sequential so `delivered` target-language context is 100% preserved within every scene.
  - Gives each worker its own `TranslationProvider` client (`x-opencode-session`) and warm chain affinity to preserve prompt cache hits.
  - Adds bounded exponential backoff retry (`Retry-After` aware) for strictly unbilled `HTTP 429` rate-limit responses.
  - Raises Live HTTP client timeout from `45s` to `300s` for reasoning models (e.g. DeepSeek V4.1 Flash).
- **Guided Live API (RPG Maker MV/MZ & VX Ace)** (`backend/dazedtl/compatibility/manual_worker.py`, `manual.py`):
  - Layers `fileThreads = live_workers(...)` (default `6` on remote APIs) and `timeout = 300s` during Live runs without altering saved settings, estimates, or Batch jobs.
- **Non-English target language propagation** (`backend/dazedtl/translation/guided_context.py`, `images/service.py`, `engine/util/prompt_pair.py`):
  - Includes `pair_note(source, target)` in copied Guided assistant briefs (`setup` / Names & glossary, `wrap`, `walkthrough`, `advanced`, and Guided image discovery/editing) so non-English targets such as `Português (BR)` are honored instead of falling back to English guidance.
  - Preserves uppercase region qualifiers (e.g. `(BR)`) in `run_language()` instead of lowercasing them with `.capitalize()`.
- **Unity BepInEx plugin templates** (`Unity BepInEx Translation Plugin Template` + `Reference Pipelines` `TranslationStore.cs` & `engine-unity-mono.md`):
  - Fixes catastrophic regex backtracking (`O(N^k)` freezes / "Not Responding") in `BuildPattern` by collapsing verbatim adjacent placeholder runs (e.g. `{0}{3}{1}{4}`), skipping uncollapsible adjacent-placeholder or zero-literal patterns, pre-checking ordered literal anchors before invoking regexes, and applying a `20ms` `Regex` match timeout.
  - Documents per-instance `ConditionalWeakTable<TextAsset, ...>` caching for `TextAsset.get_text` hooks to avoid repeated hashing on the main thread.

## Using on Linux

```bash
git clone https://github.com/Darkiu1337/DazedTL.git
cd DazedTL
./START.sh
```

You can configure both in the app under **Settings → Performance** (changes apply to the next translation run), or override them via environment variables when launching:

To adjust concurrency (1–10 workers):

```bash
DAZEDTL_LIVE_WORKERS=6 ./START.sh
```

To also parallelize independent events **inside** large RPG Maker MV/MZ files (`CommonEvents.json` and `Map*.json` with 1,000+ translatable units by default), while keeping every event sequential with its own `x-opencode-session` prompt cache:

```bash
DAZEDTL_PARALLEL_EVENTS=1 ./START.sh
```

You can combine both and optionally override the minimum file size threshold:

```bash
DAZEDTL_LIVE_WORKERS=10 DAZEDTL_PARALLEL_EVENTS=1 DAZEDTL_PARALLEL_EVENTS_MIN_UNITS=1000 ./START.sh
```

`DAZEDTL_PARALLEL_EVENTS` is off by default and always stays sequential for estimates, speaker parsing, preflight counting, and Batch phases.

## Syncing with upstream DazedTL

```bash
git remote add upstream https://github.com/dazedanon/DazedTL.git  # once
git fetch upstream
git rebase upstream/main
git push --force-with-lease
```
