# DazedTL Parallel Live Fork

Fork of [dazedanon/DazedTL](https://github.com/dazedanon/DazedTL) with parallel Live API translation enabled for both **Assistant-led** and **Guided (RPG Maker)** workflows while preserving intra-scene context and prompt caching.

## Changes over upstream

- **Assistant-led Live API** (`backend/dazedtl/translation/runner.py`, `worker.py`, `jobs.py`, `compatibility/translation.py`):
  - Translates independent scenes/files and pure UI requests in parallel (default **5 workers** on remote APIs such as OpenCode Go; automatically **1** on local servers such as LM Studio).
  - Keeps split scenes strictly sequential so `delivered` target-language context is 100% preserved within every scene.
  - Gives each worker its own `TranslationProvider` client (`x-opencode-session`) and warm chain affinity to preserve prompt cache hits.
  - Adds bounded exponential backoff retry (`Retry-After` aware) for strictly unbilled `HTTP 429` rate-limit responses.
  - Raises Live HTTP client timeout from `45s` to `300s` for reasoning models (e.g. DeepSeek V4.1 Flash).
- **Guided Live API (RPG Maker MV/MZ & VX Ace)** (`backend/dazedtl/compatibility/manual_worker.py`, `manual.py`):
  - Layers `fileThreads = live_workers(...)` (default `5` on remote APIs) and `timeout = 300s` during Live runs without altering saved settings, estimates, or Batch jobs.

## Using on Linux

```bash
git clone https://github.com/Darkiu1337/DazedTL.git
cd DazedTL
./START.sh
```

To adjust concurrency (1–10 workers):

```bash
DAZEDTL_LIVE_WORKERS=6 ./START.sh
```

## Syncing with upstream DazedTL

```bash
git remote add upstream https://github.com/dazedanon/DazedTL.git  # once
git fetch upstream
git rebase upstream/main
git push --force-with-lease
```
