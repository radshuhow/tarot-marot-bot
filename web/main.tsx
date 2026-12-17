import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import tg from "@twa-dev/sdk";
import { motion } from "framer-motion";
import {
  Moon,
  Sun,
  Star,
  History,
  User,
  Compass,
  Settings,
  ChevronRight,
} from "lucide-react";
import "./style.css";
tg.ready();
async function api(path: string, method = "GET", body?: any) {
  const response = await fetch("/api/" + path, {
    method,
    headers: { Authorization: tg.initData, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const value = await response.json();
  if (!response.ok)
    throw Error(
      typeof value.detail === "string" ? value.detail : "Проверьте данные",
    );
  return value;
}
function Reading({ r }: { r: any }) {
  return (
    <article>
      <small>
        {r.day} · {r.spread}
      </small>
      <h2>{r.question}</h2>
      <div className="flex flex-wrap justify-center gap-2">
        {r.cards.map((c: any) => (
          <div className="face" key={c.name}>
            <small>{c.position}</small>
            {c.id != null && (
              <img
                alt={c.name}
                style={{ transform: c.reversed ? "rotate(180deg)" : "" }}
                src={"/cards/" + c.id + ".svg"}
              />
            )}
            <small>{c.reversed ? "Перевёрнутая" : "Прямая"}</small>
            {c.name}
            <small>{c.theme}</small>
          </div>
        ))}
      </div>
      {Object.entries(r.facts || {}).map(([k, v]) => (
        <p key={k}>
          {k} · {String(v)}
        </p>
      ))}
      <p>{r.answer}</p>
    </article>
  );
}
function App() {
  const [saved, favorites] = useState<any[]>([]);
  const {
    data: m,
    error,
    refetch,
  } = useQuery({ queryKey: ["me"], queryFn: () => api("me"), retry: false });
  const [page, go] = useState("Сегодня"),
    [q, ask] = useState(""),
    [spread, choose] = useState(""),
    [picks, set] = useState<number[]>([]),
    [result, show] = useState<any>(),
    [busy, wait] = useState(false),
    [msg, tell] = useState(""),
    [stats, report] = useState<any>(),
    [partner, pair] = useState(""),
    [id, request] = useState(crypto.randomUUID());
  if (!m) return <main>{error?.message || "✦"}</main>;
  function nav(s: string) {
    go(s);
    tell("");
    window.scrollTo(0, 0);
  }
  async function run(fn: () => Promise<void>) {
    wait(true);
    tell("");
    try {
      await fn();
      await refetch();
    } catch (e: any) {
      tell(e.message);
    } finally {
      wait(false);
    }
  }
  function start(s: string, question = "") {
    choose(s);
    ask(question);
    set([]);
    request(crypto.randomUUID());
    nav("Выбор карт");
  }
  const n = m.spreads[spread]?.length;
  const profile = m.profile;
  const labels: any = {
    name: "Имя",
    birth: "Дата рождения",
    gender: "Пол",
    status: "Семейное положение",
    language: "Язык интерпретации",
    zone: "Часовой пояс",
  };
  return (
    <main>
      <header>
        <b>✧ {m.brand}</b>
        <button onClick={() => nav("Тарифы")}>
          {m.plan} · {m.left} ✦
        </button>
      </header>
      {m.test && <small>ТЕСТОВЫЙ РЕЖИМ · БЕЗ AI И ОПЛАТЫ</small>}
      <motion.section
        key={page}
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
      >
        {page === "Сегодня" ? (
          <>
            <div className="hero">
              <div className="orb">☽</div>
              <small>
                {new Date().toLocaleDateString("ru", {
                  day: "numeric",
                  month: "long",
                })}
              </small>
              <h1>Карта дня</h1>
              <p>
                Одна карта для размышления
                <br />о сегодняшнем дне
              </p>
              <button className="primary" onClick={() => start("Карта дня")}>
                Выбрать карту ✧
              </button>
            </div>
            <button
              className="row"
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await api("bonus", "POST");
                  tell("Добавлен один запрос");
                })
              }
            >
              ✦ Получить бонус дня
            </button>
            <h2>Мои практики</h2>
            {["Задать вопрос", "Гороскоп", "Нумерология", "Совместимость"].map(
              (s, i) => {
                const Icon = [Star, Sun, Moon, Compass][i];
                return (
                  <button
                    className="row"
                    key={s}
                    onClick={() => (i ? start(s) : nav(s))}
                  >
                    <Icon />
                    {s}
                    <ChevronRight className="ml-auto" />
                  </button>
                );
              },
            )}
          </>
        ) : (
          <>
            <button onClick={() => nav("Сегодня")}>← На главную</button>
            <h1>{page}</h1>
          </>
        )}
        {page === "Задать вопрос" && (
          <>
            {Object.keys(m.questions).map((k) => (
              <details key={k}>
                <summary>{k}</summary>
                {m.questions[k].map((s: string) => (
                  <button
                    className="row"
                    key={s}
                    onClick={() => {
                      ask(s);
                      nav("Расклад");
                    }}
                  >
                    {s}
                  </button>
                ))}
              </details>
            ))}
            <input
              placeholder="Свой вопрос · VIP"
              onChange={(e) => ask(e.target.value)}
            />
            <button disabled={!q} onClick={() => nav("Расклад")}>
              Продолжить →
            </button>
          </>
        )}
        {page === "Расклад" && (
          <>
            <p>{q}</p>
            {Object.keys(m.spreads)
              .slice(0, 6)
              .map((s) => (
                <button className="row" key={s} onClick={() => start(s, q)}>
                  {s}
                </button>
              ))}
          </>
        )}
        {page === "Выбор карт" && (
          <>
            <h2>{spread}</h2>
            <p>{q}</p>
            {spread === "Совместимость" && (
              <label>
                Дата рождения партнёра
                <input type="date" onChange={(e) => pair(e.target.value)} />
              </label>
            )}
            {!!n && (
              <>
                <p>
                  Выбрано {picks.length} из {n} · листайте колоду →
                </p>
                <div className="deck">
                  {Array.from({ length: 78 }, (_, i) => (
                    <button
                      aria-label={"Карта " + (i + 1)}
                      className={picks.includes(i) ? "selected" : ""}
                      key={i}
                      onClick={() =>
                        set(
                          picks.includes(i)
                            ? picks.filter((j) => j !== i)
                            : picks.length < n
                              ? [...picks, i]
                              : picks,
                        )
                      }
                    >
                      ✧
                    </button>
                  ))}
                </div>
              </>
            )}
            <button
              className="primary"
              disabled={busy || picks.length !== n}
              onClick={() =>
                run(async () => {
                  show(
                    await api("read", "POST", {
                      key: id,
                      question: q,
                      spread,
                      picks,
                      partner:
                        spread === "Совместимость" ? partner || null : null,
                    }),
                  );
                  nav("Результат");
                })
              }
            >
              {busy ? "Читаем символы…" : "Получить ответ"}
            </button>
          </>
        )}
        {page === "Результат" && (
          <>
            <Reading r={result} />
            <button
              onClick={() =>
                run(async () => {
                  await api("save/" + result.reading_id, "POST");
                  tell("В избранном");
                })
              }
            >
              ☆ Сохранить
            </button>
            <button
              onClick={() =>
                run(async () => {
                  await navigator.clipboard.writeText(result.answer);
                  tell("Текст скопирован");
                })
              }
            >
              Скопировать ответ
            </button>
            <button onClick={() => nav("Задать вопрос")}>Задать вопрос</button>
          </>
        )}
        {page === "История" && (
          <button
            className="row"
            onClick={() =>
              run(async () => {
                favorites(await api("saved"));
                nav("Избранное");
              })
            }
          >
            ☆ Избранное
          </button>
        )}
        {page === "Избранное" &&
          (saved.length
            ? saved.map((r, i) => <Reading r={r} key={i} />)
            : "Нет сохранённых раскладов")}
        {page === "История" &&
          (m.history.length
            ? m.history.map((r: any, i: number) => <Reading key={i} r={r} />)
            : "Ваши расклады появятся здесь")}
        {page === "Профиль" && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const data: any = Object.fromEntries(
                new FormData(e.currentTarget),
              );
              run(async () => {
                await api("me", "PUT", {
                  ...data,
                  notifications: !!data.notifications,
                  birth: data.birth || null,
                });
                tell("Сохранено");
              });
            }}
          >
            {Object.keys(labels).map((k) => (
              <label key={k}>
                {labels[k]}
                <input
                  name={k}
                  type={k === "birth" ? "date" : "text"}
                  defaultValue={
                    profile[k] ??
                    (k === "zone"
                      ? Intl.DateTimeFormat().resolvedOptions().timeZone
                      : k === "language"
                        ? "ru"
                        : "")
                  }
                />
              </label>
            ))}
            <label>
              <input
                style={{ width: 20 }}
                name="notifications"
                type="checkbox"
                defaultChecked={profile.notifications}
              />{" "}
              Напоминания
            </label>
            {m.invite && (
              <label>
                Пригласить друга
                <input readOnly value={m.invite} />
              </label>
            )}
            <button className="primary">Сохранить</button>
          </form>
        )}
        {page === "Тарифы" &&
          Object.entries<any>(m.plans).map(([k, v]) => (
            <article key={k}>
              <h2>
                {k} · {v.rub} ₽/мес.
              </h2>
              {v.limit} запр. {k === "FREE" ? "в месяц" : "в день"} ·{" "}
              {k === "VIP"
                ? "Все расклады и свой вопрос"
                : k === "PREMIUM"
                  ? "Все расклады"
                  : "Базовые расклады"}
              {!m.test && m.stars[k] && (
                <button
                  className="row"
                  onClick={() =>
                    run(async () =>
                      tg.openInvoice(await api("invoice/" + k, "POST")),
                    )
                  }
                >
                  Заменить тариф на 30 дней без автопродления · {m.stars[k]} ⭐
                </button>
              )}
            </article>
          ))}
        {page === "Управление" && (
          <>
            <p>{JSON.stringify(stats)}</p>
            {["questions", "plans"].map((k) => (
              <form
                key={k}
                onSubmit={(e) => {
                  e.preventDefault();
                  const text = e.currentTarget.elements.namedItem(
                    "json",
                  ) as HTMLTextAreaElement;
                  run(async () => {
                    await api("admin/" + k, "PUT", JSON.parse(text.value));
                    tell("Сохранено");
                  });
                }}
              >
                <textarea
                  name="json"
                  rows={10}
                  defaultValue={JSON.stringify(m[k], null, 2)}
                />
                <button>Сохранить {k}</button>
              </form>
            ))}
          </>
        )}
      </motion.section>
      <p role="status">{msg}</p>
      <footer>Для развлечения и самопознания</footer>
      <nav>
        {[
          "Сегодня",
          "История",
          "Профиль",
          ...(m.admin ? ["Управление"] : []),
        ].map((s, i) => {
          const Icon = [Moon, History, User, Settings][i];
          return (
            <button
              className={s === page ? "active" : ""}
              key={s}
              onClick={() => {
                nav(s);
                if (i === 3) run(async () => report(await api("admin")));
              }}
            >
              <Icon />
              {s}
            </button>
          );
        })}
      </nav>
    </main>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={new QueryClient()}>
    <App />
  </QueryClientProvider>,
);
