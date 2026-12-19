import {
  lazy,
  Suspense,
  useState,
  useEffect,
  useCallback,
  useRef,
} from "react";
import { createRoot } from "react-dom/client";
import {
  CloudUpload,
  ChartNoAxesCombined,
  MessagesSquare,
  Map,
  BookOpen,
  ShieldCheck,
  LoaderCircle,
  LogOut,
} from "lucide-react";
import "@fontsource-variable/dm-sans/index.css";
import "@fontsource/instrument-serif/latin-400.css";
import "@fontsource/instrument-serif/latin-400-italic.css";
import "./style.css";
import Login from "./Login";
import {
  type Page,
  type State,
  type Session,
  type Props,
  request,
  execute,
  message,
} from "./api";
const pages = {
  Upload: lazy(() => import("./Upload")),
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
  analyze: "Checking patterns and evidence",
  upload: "Reading entries",
  sample: "Loading sample year",
  story: "Writing and checking your story",
  plan: "Checking milestones against past capacity",
  ask: "Reviewing your sources",
  privacy: "Updating privacy",
};
export function App() {
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState("");
  const channel = useRef<BroadcastChannel | null>(null);
  const generation = useRef(0);
  const load = useCallback(async () => {
    const current = ++generation.current;
    setSession(undefined);
    setError("");
    try {
      const response = await request("session");
      const result: Session = await response.json();
      if (current === generation.current) setSession(result);
    } catch (e) {
      if (current === generation.current) setError(message(e));
    }
  }, []);

  useEffect(() => {
    void load();
    window.addEventListener("yearline:expired", load);
    channel.current =
      typeof BroadcastChannel !== "undefined"
        ? new BroadcastChannel("yearline-session")
        : null;
    channel.current?.addEventListener("message", load);
    return () => {
      channel.current?.close();
      window.removeEventListener("yearline:expired", load);
    };
  }, [load]);

  if (!session) {
    return (
      <main className="wrap">
        {error ? (
          <p role="alert">
            {error} <button onClick={load}>Retry</button>
          </p>
        ) : (
          <p role="status">Opening Yearline…</p>
        )}
      </main>
    );
  }
  if ("demo" in session) {
    return (
      <Login
        {...session}
        onLogin={(review) => {
          setSession({ review });
          channel.current?.postMessage("changed");
        }}
      />
    );
  }
  return (
    <Workspace
      initial={session.review}
      onExit={() => {
        channel.current?.postMessage("changed");
        void load();
      }}
    />
  );
}

function Workspace({
  initial,
  onExit,
}: {
  initial: State;
  onExit: () => void;
}) {
  const [state, update] = useState(initial),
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
        if (url === "story") update((s) => ({ ...s, story: null }));
        return false;
      } finally {
        start("");
        stream("");
      }
    },
    [go],
  );
  useEffect(() => {
    document.getElementById("main")?.focus();
  }, []);
  async function erase() {
    start("Signing out");
    fail("");
    try {
      await request("review", undefined, "DELETE");
      onExit();
    } finally {
      start("");
    }
  }
  function signOut() {
    if (
      state.count &&
      !window.confirm(
        "Sign out and delete this session’s entries and results? Download your story first if you want to keep it.",
      )
    )
      return;
    void erase().catch((e: unknown) => fail(message(e)));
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
          {error}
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
          <div className="account-actions">
            <button
              className="privacy"
              disabled={!!busy}
              onClick={() => open(true)}
            >
              <ShieldCheck /> Privacy
            </button>
            <button
              className="logout"
              aria-label="Sign out"
              title="Sign out"
              disabled={!!busy}
              onClick={signOut}
            >
              <LogOut /> <span>Sign out</span>
            </button>
          </div>
        </div>
      </header>
      <main
        id="main"
        tabIndex={-1}
        className={"wrap " + (page !== "Upload" ? "narrow" : "")}
      >
        {!modal && status}
        {state.notices.map((s, i) => (
          <p className="warning" key={i}>
            {s}
          </p>
        ))}
        <Suspense fallback={<p role="status">Loading…</p>}>
          <View
            state={state}
            busy={!!busy}
            run={run}
            go={go}
            privacy={() => open(true)}
            delta={delta}
          />
        </Suspense>
        <footer>
          <span>Yearline</span>
          <span>
            {state.mode === "fake"
              ? "Demo mode · Local analysis"
              : "Powered by Gemini"}{" "}
            · {state.ttl}h session
          </span>
        </footer>
      </main>
      <Suspense fallback={null}>
        {modal && (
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
