import { useRef, useEffect, useState } from "react";
import { X, Trash2 } from "lucide-react";
import { type Props, hidden, message } from "./api";
import { Source, useRecords } from "./components";

export default function Privacy({
  state,
  busy,
  run,
  close,
  erase,
}: {
  state: Props["state"];
  busy: boolean;
  run: Props["run"];
  close: () => void;
  erase: () => Promise<void>;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [query, set] = useState(""),
    [page, select] = useState(1),
    [confirm, show] = useState(false),
    [error, fail] = useState("");
  const { result, error: loadError } = useRecords(query, state.version, page);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog ref={ref} onCancel={close} aria-labelledby="privacyHeading">
      <div className="spread">
        <h2 id="privacyHeading">Privacy & data</h2>
        <button className="link" aria-label="Close privacy" onClick={close}>
          <X />
        </button>
      </div>
      <p>
        {hidden(state)} of {state.count} entries private. Private entries can
        inform personal analysis, but are excluded from stories.
      </p>
      <p>
        Data expires after {state.ttl} hours without changes.{" "}
        {state.mode === "gemini"
          ? "Analysis sends relevant entries, including private entries, to Gemini."
          : "Demo mode uses local rules. No entries go to Gemini."}
      </p>
      {!!state.count && (
        <>
          <p className="warning">
            Changing visibility resets insights, versions, conversation, plan
            and story. Check privacy before analyzing.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const fields = Object.fromEntries(new FormData(e.currentTarget));
              const rule = Object.fromEntries(
                Object.entries(fields).filter(([, v]) => v),
              );
              if (Object.keys(rule).length < 2) {
                fail("Select a source or enter a keyword or date.");
                return;
              }
              fail("");
              void run("privacy", rule);
            }}
          >
            <div className="filters">
              <label>
                Source
                <select name="source">
                  <option value="">All sources</option>
                  {state.sources.map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </label>
              <label>
                Keyword or tag
                <input name="keyword" maxLength={100} />
              </label>
              <label>
                From
                <input name="start" type="date" />
              </label>
              <label>
                Through
                <input name="end" type="date" />
              </label>
            </div>
            <div className="spread">
              <label>
                Mark as
                <select name="visibility">
                  <option>private</option>
                  <option>public</option>
                </select>
              </label>
              <button disabled={busy}>Apply to matches</button>
            </div>
          </form>
          {state.changed !== undefined && (
            <p role="status">{state.changed} entries changed.</p>
          )}
          <h3>Source entries</h3>
          <input
            type="search"
            maxLength={100}
            value={query}
            aria-label="Search sources"
            placeholder="Search sources"
            onChange={(e) => {
              set(e.target.value);
              select(1);
            }}
          />
          {loadError ? (
            <p role="alert">{loadError}</p>
          ) : !result ? (
            <p>Loading…</p>
          ) : (
            <>
              <p role="status">
                {result.total} {result.total === 1 ? "entry" : "entries"}
              </p>
              {result.items.map((r) => (
                <div
                  key={r.id}
                  role="group"
                  aria-label={`${r.source}, ${r.timestamp?.slice(0, 10) ?? "Undated"}`}
                >
                  <Source item={r} />
                  <button
                    disabled={busy}
                    className="link"
                    onClick={() =>
                      run("privacy", {
                        id: r.id,
                        visibility:
                          r.visibility === "public" ? "private" : "public",
                      })
                    }
                  >
                    Make {r.visibility === "public" ? "private" : "public"}
                  </button>
                </div>
              ))}
              <div className="spread">
                <button
                  className="link"
                  disabled={page === 1}
                  onClick={() => select(page - 1)}
                >
                  Previous
                </button>
                Page {page}
                <button
                  className="link"
                  disabled={page * 10 >= result.total}
                  onClick={() => select(page + 1)}
                >
                  Next
                </button>
              </div>
            </>
          )}
        </>
      )}
      {error && <p role="alert">{error}</p>}
      {confirm ? (
        <div className="warning">
          <p>
            Permanently delete all sources and results in this session and sign
            out?
          </p>
          <div className="line">
            <button
              disabled={busy}
              className="danger"
              onClick={() => erase().catch((e: unknown) => fail(message(e)))}
            >
              Yes, delete everything
            </button>
            <button className="link" onClick={() => show(false)}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <button disabled={busy} className="link red" onClick={() => show(true)}>
          <Trash2 /> Delete all my data
        </button>
      )}
    </dialog>
  );
}
