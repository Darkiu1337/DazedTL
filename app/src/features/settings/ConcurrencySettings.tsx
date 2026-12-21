import { useEffect, useRef, useState } from "react";
import { api } from "../../api/client";
import type { ConcurrencySettings as Values } from "../../api/contracts";
import { useAction } from "../../state/useAction";
import {
  shortcutKeys,
  shortcutLabel,
  useSaveForm,
} from "../../state/useShortcut";
import { ActionBar } from "../../ui/ActionBar";
import { Button } from "../../ui/Button";
import { Feedback, Message } from "../../ui/Feedback";
import { CheckField, FieldRow } from "../../ui/FieldRow";
import { PageBody } from "../../ui/PageLayout";

type Draft = {
  liveWorkers: string;
  parallelEvents: boolean;
  parallelEventsMinUnits: string;
};

const toDraft = (value: Values): Draft => ({
  liveWorkers: String(value.liveWorkers),
  parallelEvents: value.parallelEvents,
  parallelEventsMinUnits: String(value.parallelEventsMinUnits),
});

/**
 * Concurrency settings for Live API runs; saved values apply to the next
 * run without restarting DazedTL. Launch-time environment variables override
 * them when set.
 */
export default function ConcurrencySettings() {
  const form = useRef<HTMLFormElement>(null);
  useSaveForm(form);
  const action = useAction();
  const [saved, setSaved] = useState<Values | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);

  useEffect(() => {
    let active = true;
    api
      .concurrency()
      .then((value) => {
        if (!active) return;
        setSaved(value);
        setDraft(toDraft(value));
      })
      .catch((error: unknown) => {
        if (active) action.report(error);
      });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (!saved || !draft) {
    return (
      <PageBody>
        {action.error ? (
          <Message message={action.error} />
        ) : (
          <p className="muted" role="status">
            Loading performance settings…
          </p>
        )}
      </PageBody>
    );
  }

  const dirty =
    draft.liveWorkers !== String(saved.liveWorkers) ||
    draft.parallelEvents !== saved.parallelEvents ||
    draft.parallelEventsMinUnits !== String(saved.parallelEventsMinUnits);

  const save = () => {
    const liveWorkers = Number.parseInt(draft.liveWorkers.trim(), 10);
    const parallelEventsMinUnits = Number.parseInt(
      draft.parallelEventsMinUnits.trim(),
      10,
    );
    if (!Number.isInteger(liveWorkers) || liveWorkers < 1 || liveWorkers > 10) {
      action.report(
        new Error("Simultaneous files must be a whole number from 1 to 10."),
      );
      return;
    }
    if (
      !Number.isInteger(parallelEventsMinUnits) ||
      parallelEventsMinUnits < 1 ||
      parallelEventsMinUnits > 1_000_000
    ) {
      action.report(
        new Error(
          "Minimum lines per file must be a whole number from 1 to 1,000,000.",
        ),
      );
      return;
    }
    action.clear();
    void action.run(
      async () => {
        const next = await api.saveConcurrency({
          liveWorkers,
          parallelEvents: draft.parallelEvents,
          parallelEventsMinUnits,
        });
        setSaved(next);
        setDraft(toDraft(next));
      },
      "Performance settings saved. They apply to the next translation run.",
      "save",
    );
  };

  return (
    <form
      ref={form}
      className="editor-form"
      onSubmit={(event) => {
        event.preventDefault();
        save();
      }}
    >
      <PageBody>
        <p className="settings-intro">
          Controls how many remote Live API translations run at once. Changes
          apply on the next run; local endpoints stay at 1 worker, and Batch
          jobs, estimates, and speaker parsing stay sequential.
        </p>
        {saved.envOverrides.length > 0 && (
          <p className="muted" role="status">
            Overridden for this launch by environment variable
            {saved.envOverrides.length > 1 ? "s" : ""}:{" "}
            {saved.envOverrides.join(", ")}.
          </p>
        )}
        <fieldset disabled={action.busy}>
          <FieldRow
            id="concurrency-live-workers"
            label="Simultaneous files"
            help="Independent files or scenes translated at the same time on remote Live APIs (1–10). Raise carefully to avoid provider rate limits."
          >
            {(control) => (
              <input
                {...control}
                type="number"
                min={1}
                max={10}
                step={1}
                inputMode="numeric"
                value={draft.liveWorkers}
                onChange={(event) => {
                  action.clear();
                  setDraft({ ...draft, liveWorkers: event.target.value });
                }}
              />
            )}
          </FieldRow>
          <CheckField
            id="concurrency-parallel-events"
            label="Parallelize large RPG Maker event files"
            help="Splits large CommonEvents.json and Map files across workers while keeping each event sequential with its own prompt cache."
            checked={draft.parallelEvents}
            onChange={(parallelEvents) => {
              action.clear();
              setDraft({ ...draft, parallelEvents });
            }}
          />
          <FieldRow
            id="concurrency-parallel-min-units"
            label="Minimum lines per file"
            help="Files with fewer translatable commands than this stay single-threaded (default 1000)."
          >
            {(control) => (
              <input
                {...control}
                type="number"
                min={1}
                max={1000000}
                step={100}
                inputMode="numeric"
                disabled={!draft.parallelEvents}
                value={draft.parallelEventsMinUnits}
                onChange={(event) => {
                  action.clear();
                  setDraft({
                    ...draft,
                    parallelEventsMinUnits: event.target.value,
                  });
                }}
              />
            )}
          </FieldRow>
        </fieldset>
      </PageBody>
      <ActionBar
        feedback={
          <Feedback
            error={action.error}
            pending={action.busy}
            dirty={dirty}
            notice={action.notice}
          />
        }
      >
        <Button
          disabled={!dirty || action.busy}
          onClick={() => {
            action.clear();
            setDraft(toDraft(saved));
          }}
        >
          Revert
        </Button>
        <Button
          type="submit"
          variant="primary"
          title={`Save performance (${shortcutLabel.save})`}
          aria-keyshortcuts={shortcutKeys.save}
          disabled={!dirty || action.busy}
        >
          Save performance
        </Button>
      </ActionBar>
    </form>
  );
}
