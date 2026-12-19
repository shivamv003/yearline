import { useState, useRef, useEffect } from "react";
import {
  ArrowRight,
  CloudUpload,
  Files,
  TextAlignStart,
  ShieldCheck,
  FolderOpen,
  LockKeyhole,
  ChevronRight,
} from "lucide-react";
import { type Props, encode, message, hidden } from "./api";
export default function Upload({ state, busy, run, privacy, go }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [paste, setPaste] = useState(false),
    [note, setNote] = useState(""),
    [format, setFormat] = useState("txt"),
    [privateData, setPrivate] = useState(false),
    [drag, setDrag] = useState(false),
    [error, fail] = useState("");
  const ready = useRef<HTMLElement>(null);
  useEffect(() => {
    if (state.reports && state.count)
      ready.current?.scrollIntoView?.({ block: "nearest" });
  }, [state.reports, state.count]);
  async function upload(files: FileList | null) {
    if (!files?.length || busy) return;
    fail("");
    try {
      const items = Array.from(files);
      if (items.length > 10 || items.reduce((n, f) => n + f.size, 0) > 4000000)
        throw new Error("Choose up to 10 files and 4 MB per batch.");
      const accepted = items.filter((f) => f.size <= 1000000);
      if (accepted.length < items.length)
        fail("Skipped files over 1 MB. Split large files and retry.");
      if (accepted.length)
        await run("upload", {
          files: await Promise.all(
            accepted.map(async (f) => ({
              ...(await encode(f)),
              private: privateData,
            })),
          ),
        });
    } catch (e) {
      fail(message(e));
    } finally {
      if (input.current) input.current.value = "";
    }
  }
  return (
    <>
      <section className="hero">
        <div className="eyebrow">
          <span />
          Year in review
        </div>
        <h1>
          Your year, <em>in focus.</em>
        </h1>
        <p>
          Turn scattered notes, calendars, and logs into honest insights, a plan
          for next year, and a story to share.
        </p>
      </section>
      {state.mode === "gemini" && (
        <p className="assurance">
          Gemini processes relevant entries, including private entries, for
          personal analysis.
        </p>
      )}
      {state.mode === "fake" && (
        <p className="assurance">
          Offline demo · Local rules generate this review. Gemini is off.
        </p>
      )}
      {state.count > 0 && (
        <section ref={ready} className="card ready" aria-live="polite">
          <div>
            <h2>
              {state.count} {state.count === 1 ? "entry" : "entries"} ready
            </h2>
            <button className="link" onClick={privacy}>
              {state.sources.length}{" "}
              {state.sources.length === 1 ? "source" : "sources"} ·{" "}
              {hidden(state)} private <ChevronRight />
            </button>
          </div>
          <button
            disabled={busy}
            onClick={() =>
              state.insights.length
                ? go("Insights")
                : void run("analyze", {}, "Insights")
            }
          >
            {state.insights.length ? "View insights" : "Analyze my year"}
            <ArrowRight />
          </button>
        </section>
      )}
      {(state.insights.length > 0 || state.chat.length > 0 || state.story) && (
        <p className="warning">
          Adding new entries starts a fresh analysis and clears previous
          versions, chat, plan and story.
        </p>
      )}
      <div className="uploadGrid">
        <section className="card upload">
          <div className="spread">
            <h2>Add your sources</h2>
            <div className="switch">
              <button aria-pressed={!paste} onClick={() => setPaste(false)}>
                <Files />
                Files
              </button>
              <button aria-pressed={paste} onClick={() => setPaste(true)}>
                <TextAlignStart />
                Paste text
              </button>
            </div>
          </div>
          {paste ? (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (
                  await run("upload", {
                    files: [
                      {
                        name: "Pasted notes." + format,
                        data: note,
                        private: privateData,
                      },
                    ],
                  })
                )
                  setNote("");
              }}
            >
              <label htmlFor="pasted-entries">Paste your entries</label>
              <p className="muted" id="format-help">
                {format === "csv" &&
                  "Start with column names such as date, description, amount."}
                {format === "ics" &&
                  "Paste an iCalendar export starting with BEGIN:VCALENDAR."}
                {format === "json" &&
                  "Use a list of entries with “date” and “text” fields."}
                {(format === "txt" || format === "md") &&
                  "Use one entry per line. Start with a date like 2025-03-14, then describe what happened."}
              </p>
              <textarea
                id="pasted-entries"
                aria-describedby="format-help"
                required
                maxLength={300000}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder={
                  format === "txt" || format === "md"
                    ? "2025-03-14 A long day of meetings left me tired…"
                    : undefined
                }
              />
              <div className="spread">
                <select
                  aria-label="Pasted format"
                  value={format}
                  onChange={(e) => setFormat(e.target.value)}
                >
                  {["txt", "md", "csv", "json", "ics"].map((f) => (
                    <option key={f} value={f}>
                      {f.toUpperCase()}
                    </option>
                  ))}
                </select>
                <button disabled={!note.trim() || busy}>
                  Add entries <ArrowRight />
                </button>
              </div>
            </form>
          ) : (
            <div
              className={"drop " + (drag ? "drag" : "")}
              onDragOver={(e) => {
                e.preventDefault();
                setDrag(true);
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDrag(false);
                void upload(e.dataTransfer.files);
              }}
            >
              <div className="cloud">
                <CloudUpload />
              </div>
              <h3>Drag and drop files here</h3>
              <p>CSV, ICS, TXT, MD, or JSON · Up to 1 MB each</p>
              <input
                type="file"
                ref={input}
                hidden
                multiple
                accept=".txt,.md,.json,.ics,.csv"
                onChange={(e) => void upload(e.target.files)}
                aria-label="Choose files"
              />
              <button disabled={busy} onClick={() => input.current?.click()}>
                <FolderOpen /> Browse files
              </button>
            </div>
          )}
          <div className="spread footline">
            <label>
              <input
                type="checkbox"
                checked={privateData}
                onChange={(e) => setPrivate(e.target.checked)}
              />
              <LockKeyhole />
              Mark as private
            </label>
            <button className="link" onClick={privacy}>
              Privacy settings
              <ChevronRight />
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <div role="status">
            {state.reports?.map((r, i) => (
              <p className="report" key={i}>
                {r.source} · {r.accepted} added, {r.skipped} skipped{" "}
                {Object.entries(r.reasons)
                  .map(([why, n]) => why + " (" + n + ")")
                  .join(", ")}
              </p>
            ))}
          </div>
        </section>
        <aside className="card sample">
          <img src="/journal.svg" width="260" height="137" alt="" />
          <h2>Try a sample year</h2>
          <p>
            Explore a fictional year of journal entries, calendar events and
            expenses.{" "}
            {state.count > 0 &&
              "Loading it adds these records to your current review."}
          </p>
          <button
            className="secondary"
            disabled={busy}
            onClick={() => run("sample", {})}
          >
            Load sample year <ArrowRight />
          </button>
        </aside>
      </div>
      <p className="assurance">
        <ShieldCheck /> Private entries are always excluded from your shared
        story.
      </p>
    </>
  );
}
