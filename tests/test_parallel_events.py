"""Tests for opt-in parallel event translation in large RPG Maker MV/MZ files."""

import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
ENGINE = BACKEND / "dazedtl" / "engine"

for path in (BACKEND, ENGINE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

_IMPORT_ENV = {
    "api": "https://opencode.ai/inference/go/openai/v1",
    "key": "test-key",
    "model": "deepseek-v4.1-flash",
    "language": "Português (BR)",
    "timeout": "300",
    "fileThreads": "4",
    "threads": "1",
    "width": "60",
    "faceWidth": "50",
    "listWidth": "100",
    "noteWidth": "75",
    "input_cost": "2.0",
    "output_cost": "8.0",
    "batchsize": "50",
    "frequency_penalty": "0.05",
}


def _import_modules():
    with patch.dict(os.environ, _IMPORT_ENV, clear=False):
        import modules.rpgmakermvmz as mz
        import util.translation as tr
    return mz, tr


def _mk_page(n_401):
    return {"list": [{"code": 401, "parameters": [f"line {i}"]} for i in range(n_401)]}


def _mk_common_event(eid, n_401):
    page = _mk_page(n_401)
    page["id"] = eid
    return page


def _mk_map_event(eid, page_sizes, note=""):
    return {
        "id": eid,
        "note": note,
        "pages": [_mk_page(n) for n in page_sizes],
    }


class ParallelEventsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mz, cls.tr = _import_modules()

    def test_off_by_default_and_respects_threshold_and_modes(self):
        mz = self.mz
        with (
            patch.dict(
                os.environ,
                {
                    "fileThreads": "6",
                    "BATCH_PHASE": "",
                    "DAZEDTL_PARALLEL_EVENTS": "",
                    "DAZEDTL_PARALLEL_EVENTS_MIN_UNITS": "",
                },
                clear=False,
            ),
            patch.object(mz, "ESTIMATE", False),
            patch.object(mz, "SPEAKER_PARSE_MODE", False),
            patch.object(mz, "PREFLIGHT_COUNT_MODE", False),
        ):
            self.assertEqual(mz._parallel_event_workers(5000), 1)

        with patch.dict(
            os.environ,
            {
                "fileThreads": "6",
                "BATCH_PHASE": "",
                "DAZEDTL_PARALLEL_EVENTS": "1",
                "DAZEDTL_PARALLEL_EVENTS_MIN_UNITS": "",
            },
            clear=False,
        ):
            with (
                patch.object(mz, "ESTIMATE", False),
                patch.object(mz, "SPEAKER_PARSE_MODE", False),
                patch.object(mz, "PREFLIGHT_COUNT_MODE", False),
            ):
                self.assertEqual(mz._parallel_event_workers(999), 1)
                self.assertEqual(mz._parallel_event_workers(1000), 6)
            with patch.object(mz, "ESTIMATE", True):
                self.assertEqual(mz._parallel_event_workers(5000), 1)
            with patch.object(mz, "SPEAKER_PARSE_MODE", True):
                self.assertEqual(mz._parallel_event_workers(5000), 1)
            with patch.object(mz, "PREFLIGHT_COUNT_MODE", True):
                self.assertEqual(mz._parallel_event_workers(5000), 1)

        with (
            patch.dict(
                os.environ,
                {
                    "fileThreads": "6",
                    "BATCH_PHASE": "collect",
                    "DAZEDTL_PARALLEL_EVENTS": "1",
                    "DAZEDTL_PARALLEL_EVENTS_MIN_UNITS": "10",
                },
                clear=False,
            ),
            patch.object(mz, "ESTIMATE", False),
            patch.object(mz, "SPEAKER_PARSE_MODE", False),
            patch.object(mz, "PREFLIGHT_COUNT_MODE", False),
        ):
            self.assertEqual(mz._parallel_event_workers(5000), 1)

    def test_gateway_session_scope_sets_and_restores_extra_headers(self):
        tr = self.tr
        captured = []

        class FakeCompletions:
            def create(self, **kwargs):
                captured.append(kwargs)
                return "ok"

        class FakeChat:
            completions = FakeCompletions()

        class FakeOpenAI:
            chat = FakeChat()

        with (
            patch.object(tr, "openai", FakeOpenAI),
            patch.dict(
                os.environ,
                {"api": "https://opencode.ai/inference/go/openai/v1"},
                clear=False,
            ),
        ):
            tr.sendChatCompletion({"model": "m", "messages": []})
            with tr.gateway_session_scope("sess-a"):
                tr.sendChatCompletion({"model": "m", "messages": []})
                with tr.gateway_session_scope("sess-b"):
                    tr.sendChatCompletion({"model": "m", "messages": []})
                tr.sendChatCompletion({"model": "m", "messages": []})
            tr.sendChatCompletion({"model": "m", "messages": []})

        self.assertNotIn("extra_headers", captured[0])
        self.assertEqual(captured[1]["extra_headers"]["x-opencode-session"], "sess-a")
        self.assertEqual(captured[2]["extra_headers"]["x-opencode-session"], "sess-b")
        self.assertEqual(captured[3]["extra_headers"]["x-opencode-session"], "sess-a")
        self.assertNotIn("extra_headers", captured[4])

    def test_chunk_event_groups_never_splits_events(self):
        mz = self.mz
        groups = [
            (None, [(_mk_common_event(i, 60), f"common event {i}")]) for i in range(10)
        ]
        chunks = mz._chunk_event_groups(groups, target_units=150)
        self.assertEqual([len(chunk) for chunk in chunks], [2, 2, 2, 2, 2])

        # Multi-page map event stays together in one chunk even above target_units.
        map_groups = [
            (None, [(_mk_page(50), "e1")]),
            (None, [(_mk_page(100), "e2p1"), (_mk_page(100), "e2p2")]),
            (None, [(_mk_page(50), "e3")]),
        ]
        map_chunks = mz._chunk_event_groups(map_groups, target_units=150)
        self.assertEqual([len(chunk) for chunk in map_chunks], [1, 1, 1])
        self.assertEqual(len(map_chunks[1][0][1]), 2)

    def test_parallel_common_events_runs_concurrently_with_isolated_sessions_and_packers(
        self,
    ):
        mz, tr = self.mz, self.tr
        data = [None] + [_mk_common_event(i, 200) for i in range(1, 7)]
        active = 0
        max_active = 0
        seen_sessions = set()
        seen_packers = set()
        seen_filenames = set()
        seen_events = []
        lock = threading.Lock()
        saves = []

        def fake_search(page, pbar, job_list, filename):
            nonlocal active, max_active
            packer = getattr(mz._PAGE_PACKING, "packer", None)
            with lock:
                active += 1
                max_active = max(max_active, active)
                seen_sessions.add(getattr(tr._thread_local, "gateway_session", None))
                seen_packers.add(id(packer) if packer is not None else None)
                seen_filenames.add(getattr(mz.THREAD_CTX, "filename", None))
                seen_events.append(page["id"])
            time.sleep(0.08)
            with lock:
                active -= 1
            return [10, 20]

        with (
            patch.dict(
                os.environ,
                {
                    "fileThreads": "4",
                    "BATCH_PHASE": "",
                    "DAZEDTL_PARALLEL_EVENTS": "1",
                    "DAZEDTL_PARALLEL_EVENTS_MIN_UNITS": "500",
                },
                clear=False,
            ),
            patch.object(mz, "ESTIMATE", False),
            patch.object(mz, "SPEAKER_PARSE_MODE", False),
            patch.object(mz, "PREFLIGHT_COUNT_MODE", False),
            patch.object(mz, "PAGE_PACKING", True),
            patch.object(mz, "PROGRESS_SAVE_INTERVAL_SECONDS", 0.0),
            patch.object(mz, "searchCodes", side_effect=fake_search),
            patch.object(
                mz,
                "write_output",
                side_effect=lambda fn, body, newline="\n": saves.append(fn),
            ),
        ):
            out_data, out_tokens, err = mz.parseCommonEvents(data, "CommonEvents.json")

        self.assertIsNone(err)
        self.assertIs(out_data, data)
        self.assertEqual(out_tokens, [60, 120])
        self.assertEqual(sorted(seen_events), [1, 2, 3, 4, 5, 6])
        self.assertGreaterEqual(max_active, 3)
        self.assertEqual(len(seen_sessions), 4)
        self.assertNotIn(None, seen_sessions)
        self.assertEqual(len(seen_packers), 4)
        self.assertNotIn(None, seen_packers)
        self.assertEqual(seen_filenames, {"CommonEvents.json"})
        self.assertGreaterEqual(len(saves), 1)

    def test_parallel_common_events_stops_remaining_chunks_on_error(self):
        mz = self.mz
        data = [None] + [_mk_common_event(i, 200) for i in range(1, 7)]
        processed = []
        lock = threading.Lock()

        def fake_search(page, pbar, job_list, filename):
            with lock:
                processed.append(page["id"])
            time.sleep(0.05)
            if page["id"] == 1:
                raise RuntimeError("boom")
            return [5, 5]

        with (
            patch.dict(
                os.environ,
                {
                    "fileThreads": "2",
                    "BATCH_PHASE": "",
                    "DAZEDTL_PARALLEL_EVENTS": "1",
                    "DAZEDTL_PARALLEL_EVENTS_MIN_UNITS": "500",
                },
                clear=False,
            ),
            patch.object(mz, "ESTIMATE", False),
            patch.object(mz, "SPEAKER_PARSE_MODE", False),
            patch.object(mz, "PREFLIGHT_COUNT_MODE", False),
            patch.object(mz, "PAGE_PACKING", False),
            patch.object(mz, "searchCodes", side_effect=fake_search),
            patch.object(mz, "write_output", return_value=None),
        ):
            _, _, err = mz.parseCommonEvents(data, "CommonEvents.json")

        self.assertIsInstance(err, RuntimeError)
        self.assertEqual(str(err), "boom")
        self.assertLess(len(processed), 6)

    def test_parallel_map_runs_large_maps_concurrently_and_handles_event_notes(self):
        mz = self.mz
        data = {
            "displayName": "Village",
            "events": [None]
            + [_mk_map_event(i, [200, 100], note="") for i in range(1, 5)],
        }
        active = 0
        max_active = 0
        noted_events = []
        lock = threading.Lock()

        def fake_search(page, pbar, job_list, filename):
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            time.sleep(0.08)
            with lock:
                active -= 1
            return [4, 8]

        def fake_notes(event, tokens):
            with lock:
                noted_events.append(event["id"])
            tokens[0] += 1
            tokens[1] += 2

        with (
            patch.dict(
                os.environ,
                {
                    "fileThreads": "4",
                    "BATCH_PHASE": "",
                    "DAZEDTL_PARALLEL_EVENTS": "1",
                    "DAZEDTL_PARALLEL_EVENTS_MIN_UNITS": "500",
                },
                clear=False,
            ),
            patch.object(mz, "ESTIMATE", False),
            patch.object(mz, "SPEAKER_PARSE_MODE", False),
            patch.object(mz, "PREFLIGHT_COUNT_MODE", False),
            patch.object(mz, "PAGE_PACKING", False),
            patch.object(mz, "SOURCE_TEXT", 0),
            patch.object(mz, "_translate_event_notes", side_effect=fake_notes),
            patch.object(mz, "translateLBNames", return_value=[0, 0]),
            patch.object(mz, "translateAI", return_value=["Vila", [1, 1]]),
            patch.object(mz, "searchCodes", side_effect=fake_search),
            patch.object(mz, "write_output", return_value=None),
        ):
            out_data, out_tokens, err = mz.parseMap(data, "Map048.json")

        self.assertIsNone(err)
        self.assertIs(out_data, data)
        # 1 map display name + 4 events * (note [1,2] + 2 pages * [4,8]) = [37, 73]
        self.assertEqual(out_tokens, [37, 73])
        self.assertEqual(sorted(noted_events), [1, 2, 3, 4])
        self.assertGreaterEqual(max_active, 3)

    def test_concurrency_settings_persistence_validation_and_env_override(self):
        import tempfile

        from dazedtl.settings import concurrency

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            # Defaults before any file exists.
            initial = concurrency.load(ws)
            self.assertEqual(
                initial,
                {
                    "liveWorkers": 6,
                    "parallelEvents": False,
                    "parallelEventsMinUnits": 1000,
                },
            )
            saved = concurrency.save(
                ws,
                live_workers=9,
                parallel_events=True,
                parallel_events_min_units=500,
            )
            self.assertEqual(saved["liveWorkers"], 9)
            self.assertTrue(saved["parallelEvents"])
            self.assertEqual(saved["parallelEventsMinUnits"], 500)
            self.assertEqual(saved["envOverrides"], [])

            with patch.dict(
                os.environ,
                {
                    "DAZEDTL_LIVE_WORKERS": "",
                    "DAZEDTL_PARALLEL_EVENTS": "",
                    "DAZEDTL_PARALLEL_EVENTS_MIN_UNITS": "",
                },
                clear=False,
            ):
                env = concurrency.worker_env(ws)
                self.assertEqual(env["DAZEDTL_LIVE_WORKERS"], "9")
                self.assertEqual(env["DAZEDTL_PARALLEL_EVENTS"], "1")
                self.assertEqual(env["DAZEDTL_PARALLEL_EVENTS_MIN_UNITS"], "500")

            # Launch-time env vars take precedence over saved GUI settings.
            with patch.dict(
                os.environ,
                {"DAZEDTL_LIVE_WORKERS": "4", "DAZEDTL_PARALLEL_EVENTS": "0"},
                clear=False,
            ):
                env = concurrency.worker_env(ws)
                self.assertEqual(env["DAZEDTL_LIVE_WORKERS"], "4")
                self.assertEqual(env["DAZEDTL_PARALLEL_EVENTS"], "0")
                described = concurrency.describe(ws)
                self.assertIn("DAZEDTL_LIVE_WORKERS", described["envOverrides"])
                self.assertIn("DAZEDTL_PARALLEL_EVENTS", described["envOverrides"])

            with self.assertRaises(ValueError):
                concurrency.save(
                    ws,
                    live_workers=11,
                    parallel_events=False,
                    parallel_events_min_units=1000,
                )


if __name__ == "__main__":
    unittest.main()
