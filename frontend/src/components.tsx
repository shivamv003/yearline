import { useEffect, useState, memo } from "react";
import { ArrowRight, ChevronDown, LockKeyhole, FileText } from "lucide-react";
import {
  type Props,
  type Records,
  type Citation,
  type Evidence,
  request,
  message,
} from "./api";

export function useRecords(query: string, revision = 0, page?: number) {
  const [result, set] = useState<Records>();
  const [error, fail] = useState("");
  useEffect(() => {
    let active = true;
    set(undefined);
    fail("");
    const timer = setTimeout(() => {
      const response =
        page === undefined
          ? request("records?ids=" + encodeURIComponent(query))
          : request("records/search", { page, search: query });
      response
        .then((r) => r.json())
        .then((data: Records) => {
          if (active) set(data);
        })
        .catch((e: unknown) => {
          if (active) fail(message(e));
        });
    }, 180);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query, revision, page]);
  return { result, error };
}
export function Source({ item }: { item: Evidence }) {
  return (
    <div className="source">
      <small>
        <FileText />
        {item.source} · {item.timestamp?.slice(0, 10) ?? "Undated"}{" "}
        {item.visibility === "private" && (
          <>
            <LockKeyhole /> Private
          </>
        )}
      </small>
      <p>{item.text}</p>
    </div>
  );
}
function Linked({ ids }: { ids: string[] }) {
  const { result, error } = useRecords(ids.join(","));
  return error ? (
    <p role="alert">{error}</p>
  ) : !result ? (
    <p role="status">Loading evidence…</p>
  ) : (
    <>
      {result.items.map((r) => (
        <Source item={r} key={r.id} />
      ))}
    </>
  );
}
export const References = memo(function References({ ids }: { ids: string[] }) {
  const [open, set] = useState(false);
  if (!ids.length) return null;
  return (
    <div>
      <button className="link" aria-expanded={open} onClick={() => set(!open)}>
        <FileText />
        {ids.length} supporting {ids.length === 1 ? "entry" : "entries"}{" "}
        <ChevronDown />
      </button>
      {open && <Linked ids={ids} />}
    </div>
  );
});
export function Support({ item }: { item: Citation }) {
  return (
    <>
      <div className="line">
        <span className={"badge " + item.confidence}>
          {item.confidence === "low"
            ? "Thin evidence"
            : item.confidence + " confidence"}
        </span>
        {item.derived_from_private && (
          <small>
            <LockKeyhole /> Private context
          </small>
        )}
      </div>
      {item.caveats.map((c, i) => (
        <p className="muted" key={i}>
          {c}
        </p>
      ))}
      <References ids={item.evidence_ids} />
    </>
  );
}
export function Empty({ state, go, run, busy }: Props) {
  return (
    <div className="card empty">
      <h2>
        {state.count
          ? "Ready to find your patterns?"
          : "Start with a few entries"}
      </h2>
      <p>
        {state.count
          ? "Generate evidence-backed insights to continue."
          : "Add your own sources or explore a sample year."}
      </p>
      <button
        disabled={busy}
        onClick={() =>
          state.count ? void run("analyze", {}, "Insights") : go("Upload")
        }
      >
        {state.count ? "Generate insights" : "Go to upload"} <ArrowRight />
      </button>
    </div>
  );
}
export const longMonth = (n: number) =>
  new Date(2025, n - 1, 1).toLocaleString("en", { month: "long" });
