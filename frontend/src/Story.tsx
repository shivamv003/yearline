import { useState } from "react";
import { Copy, Download, ShieldCheck } from "lucide-react";
import { type Tone, type Props, hidden } from "./api";
import { Empty } from "./components";
export default function Story(props: Props) {
  const { state, busy, run, privacy } = props;
  const [tone, setTone] = useState<Tone>(state.tone),
    [status, set] = useState("");
  const story = state.story;
  const sections = story
    ? [
        ["Highlights", story.highlights],
        ["Turning points", story.turning_points],
        ["Growth", story.growth],
        ["Looking ahead", story.looking_ahead],
      ]
    : [];
  async function copy() {
    if (!story) return;
    try {
      await navigator.clipboard.writeText(
        [story.title, ...sections.map((s) => s.join("\n"))].join("\n\n"),
      );
      set("Story copied.");
    } catch {
      set("Clipboard unavailable. Select the text below or download Markdown.");
    }
  }
  return (
    <>
      <h1>Your story</h1>
      {!state.count ? (
        <Empty {...props} />
      ) : (
        <>
          <section className="card">
            <div className="spread">
              <h2>
                <ShieldCheck /> What’s left out
              </h2>
              <button className="link" onClick={privacy}>
                Manage privacy
              </button>
            </div>
            <p>
              {hidden(state)} private entries{" "}
              {Object.entries(state.omitted).map(
                ([k, v]) => " · " + v + " " + k.toUpperCase(),
              )}
              . Personal insights, chat and plan details are excluded.
            </p>
            <div className="spread">
              <label>
                Tone
                <select
                  value={tone}
                  onChange={(e) => setTone(e.target.value as Tone)}
                >
                  {["reflective", "upbeat", "concise"].map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </select>
              </label>
              <button
                disabled={busy || state.count === hidden(state)}
                onClick={() => {
                  set("");
                  void run("story", { tone });
                }}
              >
                {story ? "Regenerate story" : "Generate story"}
              </button>
            </div>
            {state.count === hidden(state) && (
              <p>Make at least one entry public to generate a story.</p>
            )}
          </section>
          {story && (
            <>
              <div className="line">
                <button className="secondary" onClick={copy}>
                  <Copy /> Copy story
                </button>
                {["md", "html"].map((fmt) => (
                  <a
                    key={fmt}
                    className="secondary"
                    download
                    href={"/api/export/" + fmt}
                  >
                    <Download />
                    {fmt === "md" ? "Markdown" : "HTML"}
                  </a>
                ))}
              </div>
              <p role="status">{status}</p>
              <article className="card story">
                <small className="kicker">{state.tone} · Share preview</small>
                <h2>{story.title}</h2>
                {sections.map(([name, text]) => (
                  <section key={name}>
                    <h3>{name}</h3>
                    <p>{text}</p>
                  </section>
                ))}
              </article>
            </>
          )}
        </>
      )}
    </>
  );
}
