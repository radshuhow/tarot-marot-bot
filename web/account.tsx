import React, { useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import {
  Bookmark,
  ChevronRight,
  Copy,
  History,
  MessageCircle,
  Moon,
  RefreshCw,
  Search,
  Settings,
  Star,
} from "lucide-react";
import {
  Account,
  Reading,
  api,
  copy,
  dayLabel,
  requestKey,
  timeZone,
} from "./client";
import { Portrait } from "./setup";
import { WeekView, normalize } from "./diary";

export type Run = (fn: () => Promise<void>, sync?: boolean) => void;
export function Journal({
  m,
  tab,
  toggle,
  show,
}: {
  m: Account;
  tab: string;
  toggle: (v: string) => void;
  show: (r: Reading) => void;
}) {
  const [query, search] = useState("");
  const favorites = tab === "Избранное";
  const writing = tab === "Заметки";
  const gpt = tab === "Медиум";
  const archive = gpt ? "gpt" : "notes";
  const saved = useQuery({
    queryKey: ["saved"],
    queryFn: () => api<Reading[]>("saved"),
    enabled: favorites,
    retry: false,
  });
  const pages = useInfiniteQuery({
    queryKey: [archive],
    enabled: writing || gpt,
    retry: false,
    initialPageParam: 0,
    queryFn: ({ pageParam }) =>
      api<Reading[]>(archive + (pageParam ? `?before=${pageParam}` : "")),
    getNextPageParam: (page) =>
      page.length === 50 ? page.at(-1)?.reading_id : undefined,
  });
  const entries =
    writing || gpt
      ? pages.data?.pages.flat()
      : favorites
        ? saved.data
        : m.history;
  const list = entries?.filter((r) =>
    normalize(
      [
        r.question,
        r.day,
        dayLabel(r.day),
        r.spread,
        r.guide && r.sections?.[0]?.title,
        r.facts?.["Знак партнёра"],
        r.note,
        ...(r.insights?.map((a) => a.followup) || []),
        ...r.cards.map((c) => c.name),
      ].join(" "),
    ).includes(normalize(query)),
  );
  return (
    <>
      <WeekView m={m} />
      <div className="tabs journal-tabs">
        <button
          aria-pressed={tab === "Недавние"}
          onClick={() => {
            toggle("Недавние");
            search("");
          }}
        >
          <History />
          Недавние
        </button>
        <button
          aria-pressed={favorites}
          onClick={() => {
            toggle("Избранное");
            search("");
          }}
        >
          <Bookmark />
          Избранное
        </button>
        <button
          aria-pressed={writing}
          onClick={() => {
            toggle("Заметки");
            search("");
          }}
        >
          Заметки
        </button>
        <button
          aria-pressed={gpt}
          onClick={() => {
            toggle("Медиум");
            search("");
          }}
        >
          Медиум
        </button>
      </div>
      {!!entries?.length && (
        <label className="search">
          <Search />
          <input
            type="search"
            aria-label="Поиск в дневнике"
            placeholder="Карта, вопрос, дата или заметка"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
        </label>
      )}
      {gpt && (
        <p className="muted">
          Сохранённые ответы Медиума доступны и после окончания тарифа.
        </p>
      )}
      {!favorites && !writing && !gpt && m.plan === "FREE" && (
        <p className="muted">
          Последние 3 результата · сохраняйте важное в избранном
        </p>
      )}
      {(favorites && saved.isError) || ((writing || gpt) && pages.isError) ? (
        <button
          className="row"
          onClick={() => (favorites ? saved.refetch() : pages.refetch())}
        >
          Не удалось загрузить. Повторить
        </button>
      ) : !list ? (
        <div className="skeleton" />
      ) : list.length === 0 ? (
        <p className="empty">
          {query
            ? "Совпадений в загруженных записях нет."
            : gpt
              ? "Здесь появятся личные расклады и ответы Медиума."
              : writing
                ? "После расклада оставьте заметку. Здесь можно будет найти её по тексту."
                : favorites
                  ? "Нажмите «В избранное» под результатом, чтобы он появился здесь."
                  : "Здесь будут ваши карты дня, расклады и прогнозы."}
        </p>
      ) : (
        list.map((r) => (
          <button
            className="row journal"
            key={r.reading_id}
            onClick={() => show(r)}
          >
            {r.cards[0]?.id != null ? (
              <img alt="" src={`/cards/${r.cards[0].id}.svg`} />
            ) : (
              <Moon />
            )}
            <span>
              <small>
                {dayLabel(r.day)} · {r.spread}
                {(r.source === "ai" || !!r.insights?.length) && " · Медиум"}
              </small>
              <strong>
                {r.question ||
                  r.cards[0]?.name ||
                  r.sections?.[0]?.title ||
                  r.spread}
              </strong>
              {r.guide && r.spread === "Совместимость" && (
                <small>
                  {r.facts["Знак"]} и {r.facts["Знак партнёра"]}
                </small>
              )}
              {r.note && <small className="excerpt">{r.note}</small>}
            </span>
            {m.favorites.includes(r.reading_id) && (
              <Bookmark className="gold" size={16} />
            )}
            <ChevronRight />
          </button>
        ))
      )}
      {(writing || gpt) && pages.hasNextPage && (
        <button
          className="secondary full"
          disabled={pages.isFetchingNextPage}
          onClick={() => pages.fetchNextPage()}
        >
          Загрузить ещё
        </button>
      )}
    </>
  );
}

export function Support({
  run,
  notify,
}: {
  run: Run;
  notify: (s: string) => void;
}) {
  const [text, write] = useState("");
  const [key, renew] = useState(requestKey);
  const statuses = { open: "Принято", working: "В работе", closed: "Закрыто" };
  const query = useQuery({
    queryKey: ["my-support"],
    queryFn: () =>
      api<
        {
          id: number;
          date: string;
          text: string;
          reply: string;
          state: keyof typeof statuses;
        }[]
      >("support"),
    retry: false,
  });
  return (
    <>
      <form
        className="panel fields"
        onSubmit={(event) => {
          event.preventDefault();
          if (!text.trim()) return;
          run(async () => {
            const ticket = await api<{ id: number }>("support", "POST", {
              key,
              text: text.trim(),
            });
            write("");
            renew(requestKey());
            notify(`Обращение №${ticket.id} принято`);
            await query.refetch();
          }, false);
        }}
      >
        <label>
          Чем вам помочь?
          <textarea
            placeholder="Например, Stars списались, а тариф не изменился"
            rows={4}
            maxLength={2000}
            required
            value={text}
            onChange={(e) => {
              write(e.target.value);
              renew(requestKey());
            }}
          />
        </label>
        <small>
          Не указывайте пароли, коды из сообщений и данные карты. Ответ появится
          в разделе «Мои обращения» ниже.
        </small>
        <button className="primary full" disabled={!text.trim()}>
          Отправить обращение
        </button>
      </form>
      <div className="panel">
        <h2>Мои обращения</h2>
        {query.error ? (
          <p>Не удалось загрузить обращения.</p>
        ) : !query.data ? (
          <div className="skeleton" />
        ) : !query.data.length ? (
          <p>У вас пока нет обращений.</p>
        ) : (
          query.data.map((item) => (
            <div key={item.id} className="oracle-answer">
              <small>
                №{item.id} · {dayLabel(item.date)} · {statuses[item.state]}
              </small>
              <p>{item.text}</p>
              {item.reply && (
                <>
                  <strong>Ответ поддержки</strong>
                  <p>{item.reply}</p>
                </>
              )}
            </div>
          ))
        )}
        <button
          className="secondary full"
          disabled={query.isFetching}
          onClick={() => query.refetch()}
        >
          <RefreshCw /> Обновить ответы
        </button>
      </div>
    </>
  );
}

export function Profile({
  m,
  run,
  notify,
  admin,
  support,
  plans,
  onSave,
  needBirth,
}: {
  m: Account;
  run: Run;
  notify: (s: string) => void;
  admin: () => void;
  support: () => void;
  plans: () => void;
  onSave: () => void;
  needBirth: boolean;
}) {
  const p = m.profile;
  return (
    <>
      <Portrait m={m} />
      <button
        className="profile-id"
        onClick={() =>
          run(async () => {
            await copy(String(m.uid));
            notify("Telegram ID скопирован");
          }, false)
        }
      >
        Telegram ID: {m.uid}
        <Copy />
      </button>
      <button className="row" onClick={plans}>
        <Star />
        <span>
          <strong>
            {m.plan} ·{" "}
            {m.plans[m.plan]?.unlimited_readings
              ? "Безлимит"
              : `Запросов: ${m.left}`}
            {m.gpt.paid && ` · Медиум: ${m.gpt.left}`}
          </strong>
          <small>Тарифы и остаток запросов</small>
        </span>
        <ChevronRight />
      </button>
      {m.admin && (
        <button className="row" onClick={admin}>
          <Settings />
          Управление
          <ChevronRight />
        </button>
      )}
      <button className="row" onClick={support}>
        <MessageCircle />
        <span>
          <strong>Поддержка</strong>
          <small>Помощь с оплатой и мои обращения</small>
        </span>
        <ChevronRight />
      </button>
      <form
        className="panel fields"
        onSubmit={(e) => {
          e.preventDefault();
          const form = Object.fromEntries(new FormData(e.currentTarget));
          run(async () => {
            await api("me", "PUT", {
              ...form,
              zone: p.zone || timeZone,
              language: form.language || p.language || "ru",
              birth: form.birth || null,
              notifications: !!form.notifications,
              reminder_hour: Number(form.reminder_hour),
            });
            onSave();
          });
        }}
      >
        <label>
          Имя
          <input
            name="name"
            autoComplete="given-name"
            defaultValue={p.name}
            maxLength={64}
            placeholder="Как к вам обращаться?"
          />
        </label>
        <label>
          Дата рождения
          <input
            required={needBirth}
            type="date"
            name="birth"
            defaultValue={p.birth || ""}
            min="1900-01-01"
            max={m.today}
          />
        </label>
        <small>Используется для гороскопа и нумерологии.</small>
        {(["gender", "status"] as const).map((key) => (
          <label key={key}>
            {key === "gender" ? "Пол" : "Статус отношений"}
            <select name={key} defaultValue={p[key] || ""}>
              <option value="">Не указывать</option>
              {[...new Set([...m.profile_options[key], p[key]])].map(
                (v) =>
                  v && (
                    <option key={v} value={v}>
                      {v}
                    </option>
                  ),
              )}
            </select>
          </label>
        ))}
        <label>
          Главная тема
          <select name="focus" defaultValue={p.focus || ""}>
            <option value="">Разные темы</option>
            {Object.entries(m.focuses).map(([k, v]) => (
              <option value={k} key={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        {m.unlimited && (
          <label>
            Язык ответов Медиума
            <select name="language" defaultValue={p.language || "ru"}>
              {p.language && !m.profile_options.language[p.language] && (
                <option value={p.language}>{p.language}</option>
              )}
              {Object.entries(m.profile_options.language).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="fact">
          <span>Часовой пояс</span>
          {(p.zone || timeZone) === "UTC" ? "Гринвич" : p.zone || timeZone}
        </div>
        <label className="toggle">
          <input
            name="notifications"
            type="checkbox"
            defaultChecked={p.notifications}
          />
          <span>
            Напоминать в Telegram{m.test ? " (в демо без отправки)" : ""}
          </span>
        </label>
        <label>
          Время напоминания
          <select name="reminder_hour" defaultValue={p.reminder_hour ?? 9}>
            {Array.from({ length: 24 }, (_, i) => (
              <option key={i} value={i}>
                {String(i).padStart(2, "0")}:00
              </option>
            ))}
          </select>
        </label>
        <button className="primary full">Сохранить профиль</button>
      </form>
      {!needBirth && (
        <button
          className="secondary full"
          onClick={() =>
            run(async () => {
              await api("onboarding", "POST", {
                token: "new",
                action: "restart",
              });
            })
          }
        >
          Пройти анкету заново
        </button>
      )}
      {m.invite && (
        <div className="panel">
          <h2>Пригласить друга</h2>
          <p>
            За первый расклад друга вы получите 1 запрос, за первую оплату — ещё
            5.
          </p>
          <button
            className="secondary"
            onClick={() =>
              run(async () => {
                await copy(m.invite);
                notify("Ссылка скопирована");
              })
            }
          >
            <Copy />
            Копировать ссылку
          </button>
        </div>
      )}
    </>
  );
}
