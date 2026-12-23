import React, { useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import {
  Bookmark,
  ChevronRight,
  Copy,
  History,
  Moon,
  Search,
  Settings,
  Star,
} from "lucide-react";
import { Account, Reading, api, copy, dayLabel, timeZone } from "./client";
import { Portrait } from "./setup";
import { WeekView, normalize } from "./diary";

export type Run = (fn: () => Promise<void>, sync?: boolean) => void;
export function Journal({
  m,
  tab,
  toggle,
  show,
  learn,
}: {
  m: Account;
  tab: string;
  toggle: (v: string) => void;
  show: (r: Reading) => void;
  learn: (id: number) => void;
}) {
  const [query, search] = useState("");
  const favorites = tab === "Избранное";
  const writing = tab === "Заметки";
  const saved = useQuery({
    queryKey: ["saved"],
    queryFn: () => api<Reading[]>("saved"),
    enabled: favorites,
    retry: false,
  });
  const notes = useInfiniteQuery({
    queryKey: ["notes"],
    enabled: writing,
    retry: false,
    initialPageParam: 0,
    queryFn: ({ pageParam }) =>
      api<Reading[]>("notes" + (pageParam ? `?before=${pageParam}` : "")),
    getNextPageParam: (page) =>
      page.length === 50 ? page.at(-1)?.reading_id : undefined,
  });
  const entries = writing
    ? notes.data?.pages.flat()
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
        r.note,
        ...r.cards.map((c) => c.name),
      ].join(" "),
    ).includes(normalize(query)),
  );
  return (
    <>
      <WeekView m={m} learn={learn} />
      <div className="tabs">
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
      {!favorites && !writing && m.plan === "FREE" && (
        <p className="muted">
          Последние 3 результата · сохраняйте важное в избранном
        </p>
      )}
      {(favorites && saved.isError) || (writing && notes.isError) ? (
        <button
          className="row"
          onClick={() => (writing ? notes.refetch() : saved.refetch())}
        >
          Не удалось загрузить. Повторить
        </button>
      ) : !list ? (
        <div className="skeleton" />
      ) : list.length === 0 ? (
        <p className="empty">
          {query
            ? "Совпадений в загруженных записях нет."
            : writing
              ? "После расклада оставьте заметку. Здесь можно будет найти её по тексту."
              : favorites
                ? "Нажмите «Сохранить» под результатом, чтобы он появился здесь."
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
              </small>
              <strong>{r.question || r.cards[0]?.name || r.spread}</strong>
              {r.note && <small className="excerpt">{r.note}</small>}
            </span>
            {m.favorites.includes(r.reading_id) && (
              <Bookmark className="gold" size={16} />
            )}
            <ChevronRight />
          </button>
        ))
      )}
      {writing && notes.hasNextPage && (
        <button
          className="secondary full"
          disabled={notes.isFetchingNextPage}
          onClick={() => notes.fetchNextPage()}
        >
          Загрузить ещё
        </button>
      )}
    </>
  );
}

export function Profile({
  m,
  run,
  notify,
  admin,
  plans,
  onSave,
  needBirth,
}: {
  m: Account;
  run: Run;
  notify: (s: string) => void;
  admin: () => void;
  plans: () => void;
  onSave: () => void;
  needBirth: boolean;
}) {
  const p = m.profile;
  return (
    <>
      <Portrait m={m} />
      <button className="row" onClick={plans}>
        <Star />
        <span>
          <strong>
            {m.plan} · {m.left} запр.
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
        <small>Используется для гороскопа, нумерологии и совместимости.</small>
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
        <label>
          Язык ответов AI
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
        <div className="fact">
          <span>Часовой пояс</span>
          {p.zone || timeZone}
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

export function Plans({
  m,
  invoice,
  reason,
  claim,
}: {
  m: Account;
  invoice: (plan: string) => void;
  reason: string;
  claim: () => void;
}) {
  return (
    <>
      {reason && <p className="quote">{reason}</p>}
      <div className="panel">
        <h2>Осталось запросов: {m.left}</h2>
        <p>
          По тарифу — {m.funds.plan} · Бонусы — {m.funds.bonus} · Куплено —{" "}
          {m.funds.purchased}
        </p>
        <small>
          Лимит обновляется{" "}
          {m.plan === "FREE" ? "1-го числа месяца" : "каждый день"} в 00:00 (
          {m.profile.zone || "UTC"}). Карта дня и гороскоп не расходуют запросы.
        </small>
        {!m.bonus_claimed && (
          <button className="secondary full" onClick={claim}>
            Забрать бонус дня · +1
          </button>
        )}
      </div>
      {Object.entries(m.plans).map(([k, v]) => (
        <div
          key={k}
          className={"panel plan " + (m.plan === k ? "current" : "")}
        >
          <div className="fact">
            <h2>{k}</h2>
            {m.plan === k && <span className="tag">Ваш тариф</span>}
            <strong>{m.stars[k] ? `${m.stars[k]} ★` : `${v.rub} ₽`}</strong>
          </div>
          <p>
            {v.limit} запр. {k === "FREE" ? "в месяц" : "в день"} ·{" "}
            {["VIP", "PREMIUM"].includes(k)
              ? "Все расклады, совместимость и нумерология"
              : "Базовые расклады"}
            {k === "VIP" && m.ai ? " и свой вопрос AI" : ""}
          </p>
          {m.plan === k && m.expires && (
            <small>Действует до {dayLabel(m.expires)}</small>
          )}
          {m.demo_plans && m.plan !== k && (
            <button className="secondary full" onClick={() => invoice(k)}>
              Попробовать {k} в демо
            </button>
          )}
          {m.stars[k] && (
            <button className="primary full" onClick={() => invoice(k)}>
              {m.plan === k ? "Продлить" : "Выбрать"} на 30 дней · {m.stars[k]}{" "}
              ★
            </button>
          )}
        </div>
      ))}
      <p className="muted">
        {Object.keys(m.stars).length
          ? "Без автопродления. При смене тарифа остаток срока не переносится. Помощь: /paysupport в чате с ботом."
          : "Покупки отключены. Цены указаны для справки за 30 дней."}
      </p>
    </>
  );
}

export function Admin({
  m,
  run,
  notify,
}: {
  m: Account;
  run: Run;
  notify: (s: string) => void;
}) {
  const stats = useQuery({
    queryKey: ["admin"],
    queryFn: () =>
      api<{
        users: number;
        events: Record<string, number>;
        requests: {
          id: number;
          uid: number;
          kind: string;
          date: string;
          text: string;
        }[];
      }>("admin"),
    retry: false,
  });
  return (
    <>
      {stats.data && (
        <div className="panel">
          <h2>Пользователи · {stats.data.users}</h2>
          {Object.entries(stats.data.events).map(([event, n]) => (
            <div className="fact" key={event}>
              <span>{event}</span>
              {n}
            </div>
          ))}
        </div>
      )}
      {stats.error && <p role="alert">{stats.error.message}</p>}
      {!!stats.data?.requests.length && (
        <details className="panel">
          <summary>Поддержка и сверка платежей</summary>
          {stats.data.requests.map((req) => (
            <div key={req.id}>
              <small>
                №{req.id} · {dayLabel(req.date)} · {req.kind} · Telegram ID{" "}
                {req.uid}
              </small>
              <p>{req.text}</p>
            </div>
          ))}
        </details>
      )}
      {(["questions", "plans"] as const).map((key) => (
        <details key={key} className="panel">
          <summary>
            {key === "questions" ? "Каталог вопросов" : "Тарифы и лимиты"}
          </summary>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const text = String(new FormData(e.currentTarget).get("json"));
              run(async () => {
                let data;
                try {
                  data = JSON.parse(text);
                } catch {
                  throw new Error("Проверьте JSON: кавычки, скобки и запятые.");
                }
                await api("admin/" + key, "PUT", data);
                notify("Изменения сохранены");
              });
            }}
          >
            <p className="muted">
              {key === "questions"
                ? "При изменении текста вопроса его связь с авторской трактовкой может потеряться."
                : "limit — запросы, rub — ориентир в рублях. Стоимость в Stars задаётся отдельно."}
            </p>
            <textarea
              name="json"
              aria-label={key}
              rows={14}
              defaultValue={JSON.stringify(m[key], null, 2)}
            />
            <button className="secondary full">Применить изменения</button>
          </form>
        </details>
      ))}
    </>
  );
}
