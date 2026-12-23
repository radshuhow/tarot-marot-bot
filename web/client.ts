import tg from "@twa-dev/sdk";

export interface Card {
  name: string;
  theme: string;
  position: string;
  id?: number;
  reversed: boolean;
}
export type InsightMode = "synthesis" | "steps" | "clarify";
export interface Section {
  title: string;
  text: string;
  kind?: "lead" | "example" | "phrase" | "step" | "repair";
}
export interface Guide {
  basis: Section[];
  journal: string;
  followup: string;
  voices?: [string, string];
}
export interface Reading {
  reading_id: number;
  spread: string;
  question: string;
  day: string;
  cards: Card[];
  facts: Record<string, string | number>;
  answer: string;
  original?: string;
  sections?: Section[];
  guide?: Guide;
  insights?: { mode: InsightMode; followup: string; sections: Section[] }[];
  summary?: Section[];
  source?: "book" | "ai" | "local";
  note?: string;
}
export type GuideExample = Pick<
  Reading,
  "spread" | "facts" | "sections" | "guide" | "original"
>;
export interface Interview {
  token: string;
  stage: string;
  title: string;
  hint: string;
  current: string;
  index: number;
  total: number;
  options: { value: string; label: string }[];
  summary: Record<string, string>;
}
export interface Account {
  profile: {
    name?: string;
    birth?: string;
    gender?: string;
    status?: string;
    zone?: string;
    language?: string;
    notifications?: boolean;
    reminder_hour?: number;
    focus?: string;
  };
  onboarding: Interview | null;
  portrait: { age: number; sign: string; element: string } | null;
  focuses: Record<string, string>;
  profile_options: {
    gender: string[];
    status: string[];
    language: Record<string, string>;
  };
  brand: string;
  test: boolean;
  demo_plans: boolean;
  uid: number;
  admin: boolean;
  ai: boolean;
  gpt_credit_price: number;
  free_summary: boolean;
  gpt: {
    paid: boolean;
    ready: boolean;
    limit: number;
    left: number;
    busy: boolean;
    blocked: boolean;
  };
  plan: string;
  plan_days: Record<string, number>;
  plans: Record<
    string,
    {
      rub: number;
      limit: number;
      gpt_limit: number;
      unlimited_readings: boolean;
    }
  >;
  expires?: string;
  stars: Record<string, number>;
  today: string;
  left: number;
  funds: { plan: number; bonus: number; purchased: number };
  unlimited: boolean;
  history: Reading[];
  daily: Record<string, Reading>;
  favorites: number[];
  spreads: Record<string, string[]>;
  questions: Record<string, string[]>;
  book_questions: string[];
  question_aliases: Record<string, string>;
  invite: string;
}

export const inTelegram = !!tg.initData;
export const timeZone =
  Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
export const dayLabel = (day: string, weekday = false) =>
  new Date(`${day.slice(0, 10)}T12:00:00`).toLocaleDateString("ru", {
    day: "numeric",
    month: "long",
    ...(weekday ? { weekday: "long" } : { year: "numeric" }),
  });

export function haptic() {
  if (inTelegram && tg.isVersionAtLeast("6.1"))
    tg.HapticFeedback.selectionChanged();
}

export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(
    () => controller.abort(),
    path === "read" || path.startsWith("gpt/") ? 55000 : 15000,
  );
  try {
    const res = await fetch("/api/" + path, {
      signal: controller.signal,
      method,
      cache: "no-store",
      headers: {
        Authorization: tg.initData || "",
        "Content-Type": "application/json",
        "X-Timezone": timeZone,
      },
      body: JSON.stringify(body),
    });
    if (res.ok && res.headers.get("content-type")?.startsWith("text/csv"))
      return (await res.blob()) as T;
    const data = await res.json().catch(() => null);
    if (!res.ok || data === null) {
      throw new Error(
        typeof data?.detail === "string" && data.detail !== "Forbidden"
          ? data.detail
          : res.status === 422
            ? "Проверьте заполненные поля."
            : "Сервис недоступен. Попробуйте ещё раз.",
      );
    }
    return data;
  } catch (error) {
    if (error instanceof TypeError || controller.signal.aborted) {
      throw new Error(
        "Не удалось получить ответ. Проверьте подключение и повторите попытку.",
      );
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

export async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const field = document.createElement("textarea");
    field.value = text;
    document.body.append(field);
    field.select();
    const success = document.execCommand("copy");
    field.remove();
    if (!success)
      throw new Error("Копирование недоступно. Выделите текст вручную.");
  }
}

export function requestKey() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  return [...bytes]
    .map(
      (n, i) =>
        ([4, 6, 8, 10].includes(i) ? "-" : "") +
        n.toString(16).padStart(2, "0"),
    )
    .join("");
}
