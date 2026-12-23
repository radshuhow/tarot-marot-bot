import React from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bookmark,
  ChevronRight,
  Copy,
  History,
  Moon,
  Settings,
  Star,
} from "lucide-react";
import { Account, Reading, api, copy, dayLabel, timeZone } from "./client";

export type Run = (fn: () => Promise<void>) => void;
export function Journal({
  m,
  favorites,
  toggle,
  show,
}: {
  m: Account;
  favorites: boolean;
  toggle: (v: boolean) => void;
  show: (r: Reading) => void;
}) {
  const saved = useQuery({
    queryKey: ["saved"],
    queryFn: () => api<Reading[]>("saved"),
    enabled: favorites,
    retry: false,
  });
  const list = favorites ? saved.data : m.history;
  return (
    <>
      <div className="tabs">
        <button aria-pressed={!favorites} onClick={() => toggle(false)}>
          <History />
          Недавние
        </button>
        <button aria-pressed={favorites} onClick={() => toggle(true)}>
          <Bookmark />
          Избранное
        </button>
      </div>
      {!favorites && m.plan === "FREE" && (
        <p className="muted">
          Последние 3 результата · сохраняйте важное в избранном
        </p>
      )}
      {favorites && saved.isError ? (
        <button className="row" onClick={() => saved.refetch()}>
          Не удалось загрузить. Повторить
        </button>
      ) : !list ? (
        <div className="skeleton" />
      ) : list.length === 0 ? (
        <p className="empty">
          {favorites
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
            </span>
            {m.favorites.includes(r.reading_id) && (
              <Bookmark className="gold" size={16} />
            )}
            <ChevronRight />
          </button>
        ))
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
        <div className="pair">
          <label>
            Пол
            <input
              name="gender"
              defaultValue={p.gender}
              maxLength={64}
              placeholder="Не указан"
            />
          </label>
          <label>
            Статус отношений
            <input
              name="status"
              defaultValue={p.status}
              maxLength={100}
              placeholder="Не указан"
            />
          </label>
        </div>
        {m.ai && (
          <label>
            Язык ответов AI
            <select name="language" defaultValue={p.language || "ru"}>
              {Object.entries({
                ru: "Русский",
                en: "English",
                de: "Deutsch",
                es: "Español",
                fr: "Français",
                it: "Italiano",
                pt: "Português",
              }).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="fact">
          <span>Часовой пояс</span>
          {p.zone || timeZone}
        </div>
        {!m.test && (
          <label className="toggle">
            <input
              name="notifications"
              type="checkbox"
              defaultChecked={p.notifications}
            />
            <span>Напоминать в Telegram в 09:00</span>
          </label>
        )}
        <button className="primary full">Сохранить профиль</button>
      </form>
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
