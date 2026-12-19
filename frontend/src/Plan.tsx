import { useState } from "react";
import { ArrowRight, LockKeyhole } from "lucide-react";
import { type Props, current } from "./api";
import { Empty, References, longMonth } from "./components";
export default function Plan(props: Props) {
  const { state, busy, run, go } = props;
  const [note, set] = useState(state.plan?.constraints ?? "");
  const plan = state.plan;
  return (
    <>
      <div className="spread">
        <h1>Year-ahead plan</h1>
        <button className="secondary" onClick={() => go("Story")}>
          Create a story
          <ArrowRight />
        </button>
      </div>
      {!state.insights.length ? (
        <Empty {...props} />
      ) : (
        <>
          <form
            className="card"
            onSubmit={(e) => {
              e.preventDefault();
              void run("plan", { note });
            }}
          >
            <label htmlFor="note">
              {plan
                ? "Adjust your plan"
                : "Any constraints for the year ahead?"}
            </label>
            <textarea
              value={note}
              id="note"
              onChange={(e) => set(e.target.value)}
              maxLength={800}
              placeholder="Fewer goals, protect March…"
            />
            <button disabled={busy}>
              {plan ? "Update plan" : "Generate plan"}
              <ArrowRight />
            </button>
          </form>
          {plan && (
            <>
              {plan.warnings.map((w) => (
                <p className="warning" key={w}>
                  {w}
                </p>
              ))}
              {plan.goals.map((goal, i) => (
                <article className="card" key={i}>
                  <small className="kicker">
                    Goal {i + 1}
                    {goal.derived_from_private && (
                      <>
                        <LockKeyhole />
                        Personal
                      </>
                    )}
                  </small>
                  <h2>{goal.title}</h2>
                  <p>{goal.habit}</p>
                  <div className="quarters">
                    {goal.milestones.map((m, j) => (
                      <div key={j}>
                        <strong>
                          Q{j + 1} · {longMonth(m.month)}
                        </strong>
                        <p>{m.action}</p>
                      </div>
                    ))}
                  </div>
                  <p>
                    <strong>Risk</strong> · {goal.risk}
                  </p>
                  <p>
                    <strong>Mitigation</strong> · {goal.mitigation}
                  </p>
                  {state.insights
                    .filter((i) => goal.insight_ids.includes(i.id))
                    .map((i) => (
                      <blockquote key={i.id}>
                        From insight v{current(i).version} · {current(i).claim}
                      </blockquote>
                    ))}
                  <References ids={goal.evidence_ids} />
                </article>
              ))}
              <section className="card">
                <h2>Assumptions</h2>
                {plan.assumptions.map((s, i) => (
                  <p key={i}>{s}</p>
                ))}
                <h2>What I’m not confident about</h2>
                {plan.uncertainties.map((s, i) => (
                  <p key={i}>{s}</p>
                ))}
              </section>
            </>
          )}
        </>
      )}
    </>
  );
}
