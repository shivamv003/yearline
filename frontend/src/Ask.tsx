import { useState } from "react";
import { Send, ArrowRight } from "lucide-react";
import { type Props } from "./api";
import { Empty, Support } from "./components";
export default function Ask(props: Props & { delta: string }) {
  const { state, busy, run, go, delta } = props;
  const [question, set] = useState("");
  async function submit(q: string) {
    if (await run("ask", { question: q })) set("");
  }
  return (
    <>
      <div className="spread">
        <h1>Ask your year</h1>
        <button className="secondary" onClick={() => go("Plan")}>
          Year-ahead plan <ArrowRight />
        </button>
      </div>
      {!state.count ? (
        <Empty {...props} />
      ) : (
        <>
          <form
            className="card"
            onSubmit={(e) => {
              e.preventDefault();
              void submit(question);
            }}
          >
            <label htmlFor="question">What would you like to understand?</label>
            <textarea
              id="question"
              value={question}
              onChange={(e) => set(e.target.value)}
              maxLength={1200}
              placeholder="Ask about your time, energy, spending, or a specific event…"
            />
            <div className="spread">
              <small>Answers can include your private entries.</small>
              <button disabled={busy || !question.trim()}>
                Ask <Send />
              </button>
            </div>
          </form>
          <div className="line">
            {[
              "Which months drained me most, and why?",
              "How much did I spend in March?",
              "What helped me focus?",
            ].map((q) => (
              <button
                key={q}
                className="secondary"
                disabled={busy}
                onClick={() => submit(q)}
              >
                {q}
              </button>
            ))}
          </div>
          {delta && <p className="card">{delta}</p>}
          <div role="status" className="sr-only">
            {state.chat.length > 0 &&
              `Answer ready for ${state.chat.at(-1)?.question}`}
          </div>
          {state.chat
            .slice()
            .reverse()
            .map((item, i) => (
              <article key={state.chat.length - i} className="card">
                <h2>{item.question}</h2>
                {item.calculation &&
                  !item.answer.includes(item.calculation) && (
                    <p className="calculation">
                      <strong>From your records</strong> {item.calculation}
                    </p>
                  )}
                <p>{item.answer}</p>
                <Support item={item} />
              </article>
            ))}
        </>
      )}
    </>
  );
}
