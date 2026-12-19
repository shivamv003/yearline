export type Page = "Upload" | "Insights" | "Ask" | "Plan" | "Story";
export type Tone = "reflective" | "upbeat" | "concise";
export interface Evidence {
  id: string;
  text: string;
  timestamp: string | null;
  source: string;
  visibility: "private" | "public";
}
export interface Records {
  total: number;
  items: Evidence[];
}
export interface Citation {
  evidence_ids: string[];
  confidence: "low" | "medium" | "high";
  caveats: string[];
  derived_from_private: boolean;
}
export interface Version extends Citation {
  claim: string;
  type: string;
  time_span: string;
  decision: string | null;
  version: number;
  reasoning: string;
  user_context: string;
}
export interface Insight {
  id: string;
  versions: Version[];
  pinned: number | null;
}
interface Answer extends Citation {
  question: string;
  answer: string;
  calculation?: string;
}
interface Month {
  month: string;
  entries: number;
  events: number;
  hours: number;
  spend: number;
  entry_change: number | null;
  unusual_load: boolean;
  drained: number;
  energized: number;
}
interface Goal {
  title: string;
  habit: string;
  risk: string;
  mitigation: string;
  milestones: { month: number; action: string }[];
  insight_ids: string[];
  evidence_ids: string[];
  derived_from_private: boolean;
}
interface Plan {
  goals: Goal[];
  assumptions: string[];
  warnings: string[];
  uncertainties: string[];
  constraints: string;
}
export interface Narrative {
  title: string;
  highlights: string;
  turning_points: string;
  growth: string;
  looking_ahead: string;
}
export interface State {
  count: number;
  version: number;
  mode: "fake" | "gemini";
  ttl: number;
  omitted: Record<string, number>;
  sources: string[];
  months: Month[];
  gaps: string[];
  insights: Insight[];
  chat: Answer[];
  plan: Plan | null;
  story: Narrative | null;
  tone: Tone;
  notices: string[];
  reports?: {
    source: string;
    accepted: number;
    skipped: number;
    reasons: Record<string, number>;
  }[];
  changed?: number;
}
export interface DemoCredentials {
  email: string;
  password: string;
}
export type Session =
  | { review: State }
  | { demo: DemoCredentials; mode: State["mode"] };
export interface Props {
  state: State;
  busy: boolean;
  run: (url: string, data?: unknown, page?: Page) => Promise<boolean>;
  go: (page: Page) => void;
  privacy: () => void;
}
export const current = (i: Insight) =>
  i.versions[(i.pinned ?? i.versions.length) - 1];
export const hidden = (s: State) =>
  Object.values(s.omitted).reduce((a, b) => a + b, 0);
export async function request(
  url: string,
  data?: unknown,
  method = data === undefined ? "GET" : "POST",
) {
  const res = await fetch("/api/" + url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    if (res.status === 401 && url !== "login") {
      window.dispatchEvent(new Event("yearline:expired"));
    }
    const result: unknown = await res.json().catch(() => null);
    throw new Error(
      result && typeof result === "object" && "message" in result
        ? String(result.message)
        : "The server could not process this request. Try again.",
    );
  }
  return res;
}
export async function execute(
  url: string,
  data: unknown,
  delta: (s: string) => void,
): Promise<State> {
  const res = await request(url, data);
  if (url !== "ask" || !res.body) return res.json();
  const stream = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "",
    text = "";
  while (true) {
    const part = await stream.read();
    if (part.done) break;
    const lines = (rest + part.value).split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) {
      if (!line) continue;
      const msg: { state?: State; delta?: string } = JSON.parse(line);
      if (msg.state) return msg.state;
      text += msg.delta ?? "";
      delta(text);
    }
  }
  throw new Error(
    "The response was interrupted. Refresh to see saved answers.",
  );
}
export const message = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong. Try again.";
export async function encode(file: File) {
  if (file.size > 1000000) throw new Error(file.name + " exceeds 1 MB.");
  const bytes = new Uint8Array(await file.arrayBuffer());
  let raw = "";
  for (let i = 0; i < bytes.length; i += 8192)
    raw += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return { name: file.name, data: btoa(raw), encoded: true };
}
