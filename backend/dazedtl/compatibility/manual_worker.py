"""Run the native job protocol using the application's frozen model policy."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def run_action(arguments):
    """The action a run's workers record their failures under, read from the
    run folder named first in their arguments."""
    import json

    from dazedtl import system

    try:
        mode = json.loads(system.read_bytes(Path(arguments[1]) / "plan.json"))["mode"]
    except OSError, ValueError, KeyError, TypeError, IndexError:
        mode = "unknown"  # The engine's worker reports the unreadable plan.
    return "manual_" + str(mode)


if __name__ == "__main__":
    from dazedtl.diagnostics import record_crashes, worker_failure

    action = run_action(sys.argv)
    record_crashes(action)
    from dazedtl.system import private_stdin

    # Stop and approval commands arrive on standard input while the per-file
    # workers start; they must not inherit that pipe.
    sys.stdin = private_stdin()
    from dazedtl.compatibility.runtime import activate

    activate()
    from desktop.backend import manual_worker, worker_failures

    from dazedtl.compatibility.worker_policy import install

    def reported(native, error):
        # The run shows every failure as a generic message.
        worker_failure(error, action)
        native(error)

    worker_failures.reported.layer("dazedtl-diagnostics", reported)

    install(coordinator=True)
    import os

    from util import translation_task

    from dazedtl.translation.runner import live_workers

    def parallel_live_files(
        native, self, matching_files, estimate_only, batch_phase=None
    ):
        if estimate_only or batch_phase:
            return native(self, matching_files, estimate_only, batch_phase)
        old_threads = os.environ.get("fileThreads")
        old_timeout = os.environ.get("timeout")
        try:
            current_threads = int(old_threads or "1")
        except ValueError:
            current_threads = 1
        try:
            current_timeout = int(old_timeout or "90")
        except ValueError:
            current_timeout = 90
        target_workers = live_workers({"endpoint": os.getenv("api", "")})
        try:
            if current_threads <= 1 and target_workers > 1:
                os.environ["fileThreads"] = str(target_workers)
            if current_timeout < 300:
                os.environ["timeout"] = "300"
            return native(self, matching_files, estimate_only, batch_phase)
        finally:
            if old_threads is None:
                os.environ.pop("fileThreads", None)
            else:
                os.environ["fileThreads"] = old_threads
            if old_timeout is None:
                os.environ.pop("timeout", None)
            else:
                os.environ["timeout"] = old_timeout

    translation_task.TranslationTask._run_files.layer(
        "dazedtl-parallel-live", parallel_live_files
    )
    # Native main resolves its per-file runner beside __file__. ROOT remains the
    # original engine root; redirect only that child entrypoint to our wrapper.
    manual_worker.__file__ = __file__
    raise SystemExit(manual_worker.main())
