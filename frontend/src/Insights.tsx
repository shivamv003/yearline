import { memo, useState } from "react";
import { ArrowRight, MessageSquarePlus, Pin } from "lucide-react";
import { type Props, type Insight, current } from "./api";
import { Support, Empty } from "./components";

function Finding({
  item,
  run,
  busy,
}: {
  item: Insight;
  run: Props["run"];
  busy: boolean;
}) {
  const v = current(item);
  const [note, setNote] = useState(""),
    [open, set] = useState(false),
    [privateNote, hide] = useState(true);
  const path = "insights/" + item.id;
  const latest = item.versions.at(-1);
  return (
    <article className="card finding" id={"item-" + item.id}>
      <div className="spread">
        <small className="kicker">{v.type.replaceAll("_", " ")}</small>
        <small>
          {item.pinned ? "Pinned · " : ""}Version {v.version}
        </small>
      </div>
      <h2>{v.claim}</h2>
      <p>{v.time_span}</p>
      {v.decision && (
        <blockquote>
          <strong>{v.decision.replaceAll("_", " ")}</strong> · {v.reasoning}
          <p>Your context · {v.user_context}</p>
        </blockquote>
      )}
      <Support item={v} />
      <div className="line actions">
        <button
          className="secondary"
          aria-expanded={open}
          onClick={() => set(!open)}
        >
          <MessageSquarePlus /> Challenge or refine
        </button>
        <button
          className="link"
          disabled={busy}
          onClick={() =>
            run(path + "/pin", { version: item.pinned ? null : v.version })
          }
        >
          <Pin />
          {item.pinned ? "Use latest" : "Pin version"}
        </button>
      </div>
      {open && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (
              await run(path + "/challenge", { note, private: privateNote })
            ) {
              setNote("");
              set(false);
            }
          }}
        >
          <label htmlFor={item.id}>What would you change?</label>
          <textarea
            id={item.id}
            value={note}
            maxLength={1200}
            onChange={(e) => setNote(e.target.value)}
            placeholder="March felt difficult because of travel…"
          />
          <div className="spread">
            <label>
              <input
                type="checkbox"
                checked={privateNote}
                onChange={(e) => hide(e.target.checked)}
              />
              Keep revision out of story
            </label>
            <button disabled={busy || !note.trim()}>Re-examine evidence</button>
          </div>
        </form>
      )}
      {latest && item.pinned && latest !== v && (
        <p>
          Latest response · {latest.decision?.replaceAll("_", " ")}. See history
          to change your pin.
        </p>
      )}
      <details>
        <summary>Version history ({item.versions.length})</summary>
        {item.versions.map((entry) => (
          <div className="history" key={entry.version}>
            <strong>
              Version {entry.version} ·{" "}
              {entry.decision?.replaceAll("_", " ") ?? "Original"}
            </strong>
            <p>{entry.claim}</p>
            {entry.user_context && <p>Your context · {entry.user_context}</p>}
            <p>{entry.reasoning}</p>
            <Support item={entry} />
            <button
              className="link"
              disabled={busy || entry.version === item.pinned}
              onClick={() => run(path + "/pin", { version: entry.version })}
            >
              Pin version {entry.version}
            </button>
          </div>
        ))}
      </details>
    </article>
  );
}
const Metrics = memo(function Metrics({
  months,
}: {
  months: Props["state"]["months"];
}) {
  return (
    <details className="card">
      <summary>Monthly activity · {months.length} periods</summary>
      <div
        className="table"
        role="region"
        aria-label="Monthly activity"
        // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex -- Keyboard users scroll wide tables with arrow keys.
        tabIndex={0}
      >
        <table aria-label="Monthly totals">
          <thead>
            <tr>
              {[
                "Month",
                "Entries",
                "Change",
                "Events",
                "Hours",
                "Spend",
                "Low energy",
                "High energy",
              ].map((s) => (
                <th key={s} scope="col">
                  {s}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {months.map((m) => (
              <tr key={m.month}>
                <th scope="row">{m.month}</th>
                <td>
                  {m.entries} {m.unusual_load && <strong>· High</strong>}
                </td>
                <td>{m.entry_change === null ? "—" : m.entry_change}</td>
                <td>{m.events}</td>
                <td>{m.hours}</td>
                <td>{m.spend}</td>
                <td>{m.drained}</td>
                <td>{m.energized}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Change compares entries with the previous recorded month. High marks
        unusually dense months. Energy counts reflect language in your entries.
        Amounts assume one currency.
      </p>
    </details>
  );
});
export default function Insights(props: Props) {
  const { state, go } = props;
  return (
    <>
      <div className="spread">
        <h1>Insights</h1>
        {!!state.count && (
          <button onClick={() => go("Ask")}>
            Ask a question <ArrowRight />
          </button>
        )}
      </div>
      {!!state.months.length && <Metrics months={state.months} />}
      {!!state.gaps.length && (
        <aside className="warning">
          <strong>Where the evidence is thin</strong>
          {state.gaps
            .filter((g) => !state.notices.includes(g))
            .map((g) => (
              <p key={g}>{g}</p>
            ))}
        </aside>
      )}
      {!state.insights.length && <Empty {...props} />}
      {state.insights.map((i) => (
        <Finding key={i.id} item={i} run={props.run} busy={props.busy} />
      ))}
    </>
  );
}
