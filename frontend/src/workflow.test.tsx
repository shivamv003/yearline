import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi, afterEach } from "vitest";
import axe from "axe-core";
import Upload from "./Upload";
import Insights from "./Insights";
import Story from "./Story";
import Ask from "./Ask";
import Login from "./Login";
import { type State, type Props } from "./api";

const state: State = {
  count: 0,
  version: 0,
  mode: "fake",
  ttl: 24,
  omitted: {},
  sources: [],
  months: [],
  gaps: [],
  insights: [],
  chat: [],
  plan: null,
  story: null,
  tone: "reflective",
  notices: [],
};
const props: Props = {
  state,
  busy: false,
  run: vi.fn().mockResolvedValue(true),
  go: vi.fn(),
  privacy: vi.fn(),
};
afterEach(() => {
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});

it("offers accessible demo access and keeps unrelated credentials local", async () => {
  const user = userEvent.setup();
  const demo = { email: "demo@yearline.example", password: "YearlineDemo" };
  const onLogin = vi.fn();
  const fetch = vi.fn().mockResolvedValue(Response.json(state));
  vi.stubGlobal("fetch", fetch);
  const { container } = render(
    <Login demo={demo} mode="gemini" onLogin={onLogin} />,
  );
  const password = screen.getByLabelText("Password");
  expect(screen.getByText(demo.email)).toBeVisible();
  expect(screen.getByText(demo.password)).toBeVisible();
  expect(screen.getByLabelText("Email")).toHaveValue(demo.email);
  await user.click(screen.getByRole("button", { name: "Show password" }));
  expect(password).toHaveAttribute("type", "text");
  await user.clear(password);
  await user.type(password, "different{Enter}");
  expect(screen.getByRole("alert")).toHaveTextContent("demo email");
  expect(fetch).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Fill in" }));
  expect(password).toHaveValue(demo.password);
  const result = await axe.run(container, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(result.violations.map((v) => v.id)).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  expect(fetch).toHaveBeenCalledWith(
    "/api/login",
    expect.objectContaining({ method: "POST", body: JSON.stringify(demo) }),
  );
  expect(onLogin).toHaveBeenCalledWith(state);
});

it("supports keyboard paste, privacy and sample import", async () => {
  const user = userEvent.setup();
  render(
    <main>
      <Upload {...props} />
    </main>,
  );
  await user.tab();
  expect(screen.getByRole("button", { name: "Files" })).toHaveFocus();
  await user.tab();
  await user.keyboard("{Enter}");
  expect(screen.getByRole("textbox")).toHaveAccessibleDescription(
    /one entry per line/,
  );
  await user.type(screen.getByRole("textbox"), "A private note");
  await user.click(screen.getByRole("checkbox"));
  await user.click(screen.getByText("Add entries"));
  expect(props.run).toHaveBeenCalledWith("upload", {
    files: [
      { name: "Pasted notes.txt", data: "A private note", private: true },
    ],
  });
  await user.click(screen.getByText("Load sample year"));
  expect(props.run).toHaveBeenCalledWith("sample", {});
});
it("has accessible controls and headings", async () => {
  const { container } = render(
    <main>
      <Upload {...props} />
    </main>,
  );
  const result = await axe.run(container, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(result.violations.map((v) => v.id)).toEqual([]);
});
it("shows weak claims, loads evidence as text and submits context", async () => {
  const user = userEvent.setup();
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      Response.json({
        total: 1,
        items: [
          {
            id: "ev",
            source: "notes",
            text: "<script>bad()</script>",
            visibility: "private",
          },
        ],
      }),
    ),
  );
  render(
    <Insights
      {...props}
      state={{
        ...state,
        count: 1,
        insights: [
          {
            id: "i",
            pinned: null,
            versions: [
              {
                version: 1,
                confidence: "low",
                type: "pattern",
                time_span: "January",
                evidence_ids: ["ev"],
                caveats: [],
                derived_from_private: true,
                decision: null,
                claim: "test",
                reasoning: "",
                user_context: "",
              },
            ],
          },
        ],
      }}
    />,
  );
  expect(screen.getAllByText("Thin evidence").length).toBeGreaterThan(0);
  await user.click(screen.getAllByText("1 supporting entry")[0]);
  await waitFor(() =>
    expect(screen.getByText("<script>bad()</script>")).toBeVisible(),
  );
  await user.click(screen.getByText("Challenge or refine"));
  await user.type(screen.getByRole("textbox"), "new context");
  await user.click(screen.getByText("Re-examine evidence"));
  expect(props.run).toHaveBeenCalledWith("insights/i/challenge", {
    note: "new context",
    private: true,
  });
});
it("disables generation when nothing is public", () => {
  render(
    <Story {...props} state={{ ...state, count: 1, omitted: { csv: 1 } }} />,
  );
  expect(screen.getByText("Generate story")).toBeDisabled();
  expect(screen.queryByText("Markdown")).not.toBeInTheDocument();
});

it("announces an answer and distinguishes recorded totals from interpretation", async () => {
  const answer = {
    question: "How much did I spend in March?",
    calculation: "Recorded spending · 300 total.",
    answer: "The two purchases were printing and supplies.",
    confidence: "medium" as const,
    evidence_ids: ["a", "b"],
    caveats: [],
    derived_from_private: false,
  };
  const { container } = render(
    <main>
      <Ask {...props} state={{ ...state, count: 2, chat: [answer] }} delta="" />
    </main>,
  );
  expect(screen.getByRole("status")).toHaveTextContent(answer.question);
  expect(screen.getByText(/300 total/)).toBeVisible();
  expect(screen.getByText(answer.answer)).toBeVisible();
  const result = await axe.run(container, {
    rules: { "color-contrast": { enabled: false } },
  });
  expect(result.violations.map((v) => v.id)).toEqual([]);
});
