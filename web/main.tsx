import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import tg from "@twa-dev/sdk";
import {
  Bookmark,
  Check,
  ChevronLeft,
  Copy,
  History,
  Layers3,
  Moon,
  RefreshCw,
  Sparkles,
  UserRound,
  X,
} from "lucide-react";
import {
  Account,
  Reading,
  api,
  copy,
  haptic,
  inTelegram,
  requestKey,
} from "./client";
import { Journal, Profile } from "./account";
import { PlanGoal, Plans } from "./plans";
import { InterviewScreen } from "./setup";
import { Library, Reflection } from "./diary";
import { GptStart, Insights, gptTitle } from "./gpt";
import {
  Deck,
  Draft,
  Home,
  Interpretation,
  Questions,
  Spreads,
  dailyCard,
  locked,
  questions,
} from "./practice";
import "@fontsource-variable/manrope";
import "@fontsource/cormorant-garamond/cyrillic-600.css";
import "@fontsource/cormorant-garamond/latin-600.css";
import "./style.css";
import "./personal.css";
import "./gpt.css";
import "./guide.css";
import "./plans.css";

tg.ready();
if (inTelegram) {
  tg.expand();
  if (tg.isVersionAtLeast("6.9")) tg.setHeaderColor("#0d0a1b");
}
const client = new QueryClient();
const Office = React.lazy(() => import("./office"));
const tabs = [
  ["Сегодня", Moon],
  [questions, Layers3],
  ["История", History],
  ["Профиль", UserRound],
] as const;
const home = "Сегодня";
const journal = "История";

function Logo() {
  return (
    <svg
      width="36"
      height="40"
      viewBox="0 0 42 46"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M21 1C24 16 27 20 41 23C27 26 24 30 21 45C18 30 15 26 1 23C15 20 18 16 21 1Z"
        stroke="currentColor"
        strokeWidth="1.6"
      />
      <path
        d="M21 11L24 20L32 23L24 26L21 35L18 26L10 23L18 20Z"
        fill="currentColor"
      />
      <circle
        cx="21"
        cy="23"
        r="16"
        stroke="currentColor"
        strokeDasharray="2 4"
      />
    </svg>
  );
}

function App() {
  const { data, error, refetch } = useQuery({
    queryKey: ["me"],
    queryFn: () => api<Account>("me"),
    retry: false,
    refetchInterval: (query) => (query.state.data?.gpt.busy ? 3000 : 300000),
  });
  if (!data)
    return (
      <main className="waiting">
        <Logo />
        {error ? (
          <>
            <h2>Не удалось открыть приложение</h2>
            <p>{error.message}</p>
            <button className="secondary" onClick={() => refetch()}>
              <RefreshCw />
              Попробовать снова
            </button>
          </>
        ) : (
          <div className="skeleton" role="status" aria-label="Загрузка" />
        )}
      </main>
    );
  if (data.onboarding)
    return (
      <InterviewScreen
        key={data.onboarding.token}
        step={data.onboarding}
        m={data}
      />
    );
  return (
    <Shell
      m={data}
      refresh={async () => {
        const res = await refetch();
        return !res.error;
      }}
    />
  );
}

function Shell({
  m,
  refresh,
}: {
  m: Account;
  refresh: () => Promise<boolean>;
}) {
  const [stack, route] = useState<string[]>(() => {
    const page = new URLSearchParams(location.search).get("page");
    if (page === "questions") return [home, questions];
    if (page === "profile") return [home, "Профиль"];
    if (page === "journal") return [home, journal];
    if (page === "plans") return [home, "Тарифы"];
    if (page === "gpt") return [home, gptTitle];
    if (page === "admin" && m.admin) return [home, "Профиль", "Управление"];
    return [home];
  });
  const page = stack[stack.length - 1];
  const office = page === "Управление";
  const [message, notify] = useState("");
  const [goal, explain] = useState<PlanGoal>({});
  const [filter, search] = useState("");
  const [group, expand] = useState("");
  const [question, ask] = useState({ text: "", gpt: false });
  const [personalQuestion, write] = useState("");
  const [draft, update] = useState<Draft>();
  const [result, show] = useState<Reading>();
  const [journalTab, toggle] = useState("Недавние");
  const [card, study] = useState<number>();
  const [busy, wait] = useState(false);
  const running = useRef(false);
  const [needBirth, birthPrompt] = useState(false);
  const saved = result && m.favorites.includes(result.reading_id);
  const title =
    page === "Выбор карт"
      ? draft?.spread
      : page === "Результат" && result?.guide
        ? result.spread
        : page;
  const active =
    tabs.filter(([name]) => stack.includes(name)).at(-1)?.[0] || home;
  useEffect(() => {
    if (new URLSearchParams(location.search).get("page") === "today")
      start(dailyCard);
    if (new URLSearchParams(location.search).has("page")) {
      const url = new URL(location.href);
      url.searchParams.delete("page");
      history.replaceState(history.state, "", url);
    }
  }, []);
  useEffect(() => {
    document.title = `${m.brand} · ${title}`;
    window.scrollTo(0, 0);
  }, [page, title, m.brand]);
  useEffect(() => {
    if (!message) return;
    const timer = window.setTimeout(() => notify(""), 5200);
    return () => clearTimeout(timer);
  }, [message]);
  useEffect(() => {
    if (!inTelegram || !tg.isVersionAtLeast("6.1")) return;
    if (page === home) {
      tg.BackButton.hide();
      return;
    }
    const handler = () => {
      if (!running.current) back();
    };
    tg.BackButton.show().onClick(handler);
    return () => {
      tg.BackButton.offClick(handler);
    };
  }, [page]);

  function nav(to: string, root = false) {
    notify("");
    if (root) birthPrompt(false);
    route((prev) =>
      root ? (to === home ? [home] : [home, to]) : [...prev, to],
    );
  }
  function back() {
    notify("");
    if (page === "Профиль") birthPrompt(false);
    route((prev) => (prev.length > 1 ? prev.slice(0, -1) : prev));
  }
  async function run(fn: () => Promise<void>, sync = true) {
    if (running.current) return;
    running.current = true;
    wait(true);
    notify("");
    try {
      await fn();
      if (sync && !(await refresh()))
        notify("Данные не обновились. Проверьте подключение.");
    } catch (e) {
      notify(e instanceof Error ? e.message : "Не удалось выполнить действие");
      if (page === "Тарифы" || (sync && m.gpt.paid)) await refresh();
    } finally {
      running.current = false;
      wait(false);
    }
  }
  function plans(intent: PlanGoal = {}) {
    explain(intent);
    if (page !== "Тарифы") nav("Тарифы");
    else window.scrollTo(0, 0);
  }
  function open(r: Reading) {
    show(r);
    nav("Результат");
  }
  function learn(id: number) {
    study(id);
    nav("Значение карты");
  }
  function choose(q: string, gpt = false) {
    const text = Object.hasOwn(m.question_aliases, q)
      ? m.question_aliases[q]
      : q;
    ask({ text, gpt: gpt && !m.book_questions.includes(text) });
    nav("Расклад");
  }
  function start(spread: string, q = "", gpt = false) {
    haptic();
    if (spread === gptTitle) {
      nav(gptTitle);
      return;
    }
    if (spread === questions) {
      nav(questions, true);
      return;
    }
    if (m.daily[spread]) {
      open(m.daily[spread]);
      return;
    }
    if (locked(m, spread)) {
      plans({ spread, question: q, gpt });
      return;
    }
    if (gpt && !m.ai) {
      plans({ spread, question: q, gpt });
      return;
    }
    if (!gpt && !m.left && spread !== dailyCard && spread !== "Гороскоп") {
      plans({ spread, question: q, more: true });
      return;
    }
    update({
      spread,
      question: q,
      picks: [],
      partner: "",
      gpt,
      consent: false,
      key: requestKey(),
    });
    if (["Совместимость", "Нумерология"].includes(spread) && !m.profile.birth) {
      birthPrompt(true);
      nav("Профиль");
      return;
    }
    nav("Выбор карт");
  }
  function resume() {
    back();
    if (goal.spread) start(goal.spread, goal.question, goal.gpt);
  }
  function claim() {
    run(async () => {
      await api("bonus", "POST");
      haptic();
      notify("Бонус получен · +1 запрос");
    });
  }
  function submit() {
    if (!draft) return;
    run(async () => {
      const reading = await api<Reading>("read", "POST", {
        key: draft.key,
        question: draft.question,
        spread: draft.spread,
        picks: draft.picks,
        consent: draft.gpt && draft.consent,
        partner: draft.partner || null,
      });
      if (draft.gpt) {
        write("");
        await client.invalidateQueries({ queryKey: ["gpt"] });
      }
      haptic();
      update(undefined);
      show(reading);
      route((prev) => [...prev.slice(0, -1), "Результат"]);
    });
  }
  function invoice(plan: string) {
    if (m.demo_plans) {
      run(async () => {
        await api("demo/plan/" + plan, "POST");
        notify(`Демо · выбран ${plan}`);
        window.scrollTo(0, 0);
      });
      return;
    }
    if (!inTelegram || !tg.isVersionAtLeast("6.1")) {
      notify("Для оплаты откройте приложение в обновлённом Telegram.");
      return;
    }
    run(async () => {
      const url = await api<string>("invoice/" + plan, "POST", {
        current_plan: m.plan,
        stars: m.stars[plan],
        limit: m.plans[plan].limit,
        gpt_limit: m.gpt.ready ? m.plans[plan].gpt_limit : 0,
      });
      tg.openInvoice(url, async (status) => {
        if (status === "paid") {
          notify("Оплата получена. Проверяем активацию…");
          for (const ms of [500, 1500, 3000, 5000]) {
            await new Promise((resolve) => setTimeout(resolve, ms));
            await refresh();
            const next = client.getQueryData<Account>(["me"]);
            if (next?.plan === plan && next.expires !== m.expires) {
              notify("Тариф активирован");
              window.scrollTo(0, 0);
              return;
            }
          }
          notify(
            "Платёж обрабатывается. Не платите повторно. Помощь: /paysupport",
          );
        } else
          notify(
            status === "cancelled"
              ? "Оплата отменена"
              : status === "pending"
                ? "Платёж в обработке"
                : "Платёж не прошёл",
          );
      });
    }, false);
  }
  return (
    <main className={office ? "office-shell" : undefined}>
      {!office && (
        <header>
          <button
            className="brand"
            disabled={busy}
            onClick={() => nav(home, true)}
          >
            <Logo />
            {m.brand}
          </button>
          <nav aria-label="Разделы">
            {tabs.map(([name, Icon], i) => (
              <button
                key={name}
                aria-current={name === active ? "page" : undefined}
                disabled={busy}
                onClick={() => {
                  nav(name, true);
                }}
              >
                <Icon />
                {i === 1 ? "Расклады" : name}
              </button>
            ))}
          </nav>
          <button
            className="balance"
            aria-label={`Тарифы: ${m.plan}, обычных запросов ${m.left}, ответов GPT ${m.gpt.left}`}
            disabled={busy}
            onClick={() => plans()}
          >
            {m.plan}
            <span />
            <Layers3 />
            {m.left}
            {m.gpt.paid && (
              <>
                <span />
                <Sparkles />
                {m.gpt.left}
              </>
            )}
          </button>
        </header>
      )}
      <section key={page} className={page === home || office ? "" : "inner"}>
        {page !== home && !office && (
          <div className="page-title">
            <button disabled={busy} onClick={back} aria-label="Назад">
              <ChevronLeft />
            </button>
            <h1>{title}</h1>
          </div>
        )}
        <fieldset disabled={busy} aria-busy={busy}>
          {page === home && (
            <Home
              m={m}
              start={start}
              bonus={claim}
              pick={choose}
              library={() => nav("Библиотека карт")}
              revisit={open}
            />
          )}
          {page === "Библиотека карт" && <Library learn={learn} />}
          {page === "Значение карты" && (
            <Library selected={card} learn={learn} />
          )}
          {page === gptTitle && (
            <GptStart
              m={m}
              value={personalQuestion}
              write={write}
              choose={(q) => choose(q, true)}
              plans={() => plans({ gpt: true })}
              history={() => {
                toggle("GPT");
                nav(journal);
              }}
            />
          )}
          {page === questions && (
            <Questions
              m={m}
              filter={filter}
              search={search}
              group={group}
              expand={expand}
              pick={choose}
              gpt={() => nav(gptTitle)}
            />
          )}
          {page === "Расклад" && (
            <Spreads
              m={m}
              question={question.text}
              gpt={question.gpt}
              change={(gpt) => ask({ ...question, gpt })}
              choose={(s) => start(s, question.text, question.gpt)}
            />
          )}
          {page === "Выбор карт" && draft && (
            <Deck
              m={m}
              draft={draft}
              update={update}
              busy={busy}
              submit={submit}
            />
          )}
          {page === "Результат" && result && (
            <>
              <Interpretation m={m} r={result} learn={learn} />
              <div className="actions">
                <button
                  className="secondary"
                  aria-pressed={!!saved}
                  onClick={() =>
                    run(async () => {
                      await api(
                        "save/" + result.reading_id,
                        saved ? "DELETE" : "POST",
                      );
                      await client.invalidateQueries({ queryKey: ["saved"] });
                      notify(
                        saved
                          ? "Убрано из избранного"
                          : "Сохранено в избранном",
                      );
                    })
                  }
                >
                  {saved ? <Check /> : <Bookmark />}
                  {saved ? "В избранном" : "В избранное"}
                </button>
                <button
                  className="secondary"
                  onClick={() =>
                    run(async () => {
                      await copy(
                        [
                          result.question || result.spread,
                          result.cards.map((c) => c.name).join(", "),
                          result.answer,
                        ]
                          .filter(Boolean)
                          .join("\n\n"),
                      );
                      notify("Текст скопирован");
                    }, false)
                  }
                >
                  <Copy />
                  Копировать
                </button>
              </div>
              <div className="saved-hint">
                <small>Повторный просмотр бесплатный</small>
                <button
                  onClick={() =>
                    document
                      .getElementById("reflection")
                      ?.scrollIntoView({ block: "center" })
                  }
                >
                  К заметке
                </button>
              </div>
              <Insights
                key={result.reading_id}
                m={m}
                reading={result}
                show={show}
                run={run}
                notify={notify}
                plans={() => plans({ gpt: true })}
              />
              <Reflection m={m} r={result} run={run} notify={notify} />
              <button
                className="primary full"
                onClick={() => nav(questions, true)}
              >
                {questions}
              </button>
            </>
          )}
          {page === journal && (
            <Journal
              m={m}
              tab={journalTab}
              toggle={toggle}
              show={open}
              learn={learn}
            />
          )}
          {page === "Профиль" && (
            <>
              {needBirth && (
                <p className="quote">
                  Чтобы продолжить, укажите дату рождения.
                </p>
              )}
              <Profile
                m={m}
                needBirth={needBirth}
                run={run}
                notify={notify}
                plans={() => plans()}
                admin={() => nav("Управление")}
                onSave={() => {
                  if (needBirth) {
                    birthPrompt(false);
                    route((prev) => [...prev.slice(0, -1), "Выбор карт"]);
                  }
                  notify("Профиль сохранён");
                }}
              />
            </>
          )}
          {page === "Тарифы" && (
            <Plans
              m={m}
              invoice={invoice}
              goal={goal}
              claim={claim}
              resume={resume}
            />
          )}
          {office && (
            <React.Suspense
              fallback={
                <div
                  className="skeleton"
                  role="status"
                  aria-label="Загрузка кабинета"
                />
              }
            >
              {m.admin ? (
                <Office m={m} run={run} notify={notify} close={back} />
              ) : (
                <button className="secondary full" onClick={back}>
                  Доступ отозван · В профиль
                </button>
              )}
            </React.Suspense>
          )}
        </fieldset>
      </section>
      {message && (
        <div role="status" className="toast">
          {message}
          <button aria-label="Закрыть" onClick={() => notify("")}>
            <X />
          </button>
        </div>
      )}
      {!office && (
        <footer>
          {m.test && <span>Демо · без AI и оплаты</span>}Для развлечения и
          самопознания
        </footer>
      )}
    </main>
  );
}

createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <App />
  </QueryClientProvider>,
);
