import { lazy, Suspense, useState, useEffect, useCallback } from "react";
import { createRoot } from "react-dom/client";
import {
  CloudUpload,
  ChartNoAxesCombined,
  MessagesSquare,
  Map,
  BookOpen,
  ShieldCheck,
  LoaderCircle,
} from "lucide-react";
import "@fontsource-variable/dm-sans/index.css";
import "@fontsource/instrument-serif/latin-400.css";
import "@fontsource/instrument-serif/latin-400-italic.css";
import "./style.css";
import Upload from "./Upload";
import {
  type Page,
  type State,
  type Props,
  request,
  execute,
  message,
} from "./api";
const pages = {
  Upload,
  Insights: lazy(() => import("./Insights")),
  Ask: lazy(() => import("./Ask")),
  Plan: lazy(() => import("./Plan")),
  Story: lazy(() => import("./Story")),
};
const icons = {
  Upload: CloudUpload,
  Insights: ChartNoAxesCombined,
  Ask: MessagesSquare,
  Plan: Map,
  Story: BookOpen,
};
const Privacy = lazy(() => import("./Privacy"));
const labels: Record<string, string> = {
  review: "Opening your review",
  analyze: "Checking patterns and evidence",
  upload: "Reading entries",
  sample: "Loading sample year",
  story: "Writing and checking your story",
  plan: "Checking milestones against past capacity",
  ask: "Reviewing your sources",
  privacy: "Updating privacy",
};
export function App() {
  const [state, update] = useState<State>(),
    [page, choose] = useState<Page>("Upload"),
    [busy, start] = useState(""),
    [error, fail] = useState(""),
    [modal, open] = useState(false),
    [delta, stream] = useState("");
  const go = useCallback((next: Page) => {
    choose(next);
    fail("");
    window.scrollTo(0, 0);
    document.getElementById("main")?.focus();
  }, []);
  const run: Props["run"] = useCallback(
    async (url, data, next) => {
      start(labels[url] ?? "Updating the insight");
      fail("");
      try {
        const result = await execute(url, data, stream);
        update(result);
        if (next) go(next);
        return true;
      } catch (e) {
        fail(message(e));
        if (url === "story") update((s) => (s ? { ...s, story: null } : s));
        return false;
      } finally {
        start("");
        stream("");
      }
    },
    [go],
  );
  useEffect(() => {
    void run("review");
  }, [run]);
  async function erase() {
    await request("review", undefined, "DELETE");
    open(false);
    update(undefined);
    go("Upload");
    await run("review");
  }
  const View = pages[page];
  const status = (
    <>
      {busy && (
        <div className="loading" role="status">
          <LoaderCircle />
          {busy}…
        </div>
      )}
      {error && (
        <div className="warning" role="alert">
          {error}{" "}
          {!state && <button onClick={() => run("review")}>Retry</button>}
        </div>
      )}
    </>
  );
  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header>
        <div className="wrap bar">
          <button className="brand" onClick={() => go("Upload")}>
            <img src="/mark.svg" width="40" height="40" alt="" />
            Yearline
          </button>
          <nav aria-label="Review steps">
            {(Object.keys(icons) as Page[]).map((key) => {
              const Icon = icons[key];
              return (
                <button
                  key={key}
                  aria-current={key === page ? "step" : undefined}
                  onClick={() => go(key)}
                >
                  <Icon />
                  {key}
                </button>
              );
            })}
          </nav>
          <button
            className="privacy"
            disabled={!state}
            onClick={() => open(true)}
          >
            <ShieldCheck />
            Privacy
          </button>
        </div>
      </header>
      <main
        id="main"
        tabIndex={-1}
        className={"wrap " + (page !== "Upload" ? "narrow" : "")}
      >
        {!modal && status}
        {state?.notices.map((s, i) => (
          <p className="warning" key={i}>
            {s}
          </p>
        ))}
        <Suspense fallback={<p role="status">Loading…</p>}>
          {state && (
            <View
              state={state}
              busy={!!busy}
              run={run}
              go={go}
              privacy={() => open(true)}
              delta={delta}
            />
          )}
        </Suspense>
        {state && (
          <footer>
            <span>Yearline</span>
            <span>
              {state.mode === "fake"
                ? "Demo mode · Local analysis"
                : "Powered by Gemini"}{" "}
              · {state.ttl}h session
            </span>
          </footer>
        )}
      </main>
      <Suspense fallback={null}>
        {modal && state && (
          <Privacy
            close={() => open(false)}
            run={async (...args) => {
              const ok = await run(...args);
              if (!ok) open(false);
              return ok;
            }}
            state={state}
            busy={!!busy}
            erase={erase}
          />
        )}
      </Suspense>
    </>
  );
}
const root = document.getElementById("root");
if (root) createRoot(root).render(<App />);
