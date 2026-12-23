import React, { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowUpRight,
  BookOpenText,
  ChartNoAxesCombined,
  ChevronDown,
  ClipboardCheck,
  Copy,
  Link2,
  MessagesSquare,
  Orbit,
  ReceiptText,
  RefreshCw,
  Settings2,
  ShieldCheck,
  UserRoundCog,
  UsersRound,
} from "lucide-react";
import type { Run } from "./account";
import { Account, api, copy } from "./client";
import { Billing, Customers, Team } from "./customers";
import { Dashboard } from "./dashboard";
import { Meter } from "./gpt";
import {
  Area,
  Desk,
  Destination,
  Loading,
  Page,
  Pager,
  Role,
  Workspace,
  sections,
  titles,
  useStaff,
  when,
} from "./staff";
import "./office.css";

const icons = {
  analytics: ChartNoAxesCombined,
  users: UsersRound,
  billing: ReceiptText,
  support: MessagesSquare,
  plans: Settings2,
  content: BookOpenText,
  gpt: Orbit,
  tracking: Link2,
  team: UserRoundCog,
  audit: ClipboardCheck,
};
const statuses = {
  open: "Новые",
  working: "В работе",
  closed: "Закрытые",
  all: "Все",
};
interface Ticket {
  id: number;
  uid: number;
  date: string;
  state: keyof typeof statuses;
  text: string;
  comment: string;
  reply: string;
  operator?: number;
  version: number;
}
function Inbox({ desk, uid }: { desk: Desk; uid?: number }) {
  const [state, filter] = useState(uid ? "all" : "open");
  const [page, turn] = useState(1);
  const query = useStaff<Page<Ticket>>(
    `support?state=${state}&page=${page}${uid ? `&uid=${uid}` : ""}`,
  );
  return (
    <>
      {uid && (
        <button
          className="desk-text"
          onClick={() => desk.go({ area: "support" })}
        >
          ID {uid} · Показать всех
        </button>
      )}
      <div className="desk-period">
        {Object.entries(statuses).map(([key, label]) => (
          <button
            key={key}
            aria-pressed={key === state}
            onClick={() => {
              filter(key);
              turn(1);
            }}
          >
            {label}
          </button>
        ))}
      </div>
      {!query.data || query.error ? (
        <Loading query={query} />
      ) : (
        <>
          {!query.data.total && (
            <div className="desk-card">
              Нет обращений с этим статусом. Здесь появятся сообщения из раздела
              «Поддержка».
            </div>
          )}
          {query.data.items.map((t) => (
            <details className="desk-card" key={`${t.id}:${t.version}`}>
              <summary>
                №{t.id} · {when(t.date)} · ID {t.uid}
              </summary>
              <p>{t.text}</p>
              <button
                className="desk-text"
                onClick={() => desk.go({ area: "users", uid: t.uid })}
              >
                Карточка пользователя
                <ArrowUpRight />
              </button>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const form = new FormData(e.currentTarget);
                  desk.change(
                    `support/${t.id}`,
                    {
                      state: form.get("state"),
                      comment: form.get("comment"),
                      reply: form.get("reply"),
                      version: t.version,
                    },
                    "Обращение обновлено",
                  );
                }}
              >
                <label>
                  Статус
                  <select name="state" defaultValue={t.state}>
                    <option value="open">Новое</option>
                    <option value="working">В работе</option>
                    <option value="closed">Закрыто</option>
                  </select>
                </label>
                <label>
                  Внутренний комментарий
                  <textarea
                    name="comment"
                    rows={3}
                    maxLength={600}
                    defaultValue={t.comment}
                  />
                </label>
                <small>
                  Пользователь не увидит этот текст. Статус не меняет платёж.{" "}
                  {t.operator && `Последнее изменение: ID ${t.operator}.`}
                </small>
                <label>
                  Ответ клиенту в профиле
                  <textarea
                    name="reply"
                    rows={3}
                    maxLength={1200}
                    defaultValue={t.reply}
                  />
                </label>
                <small>
                  Этот текст появится у клиента в разделе «Мои обращения». Не
                  запрашивайте коды и банковские данные.
                </small>
                <button className="secondary full">Сохранить обращение</button>
              </form>
            </details>
          ))}
          <Pager data={query.data} change={turn} />
        </>
      )}
    </>
  );
}

interface Entry {
  id: number;
  actor: number;
  target?: number;
  action: string;
  role: Role;
  detail: string;
  date: string;
}
function Audit() {
  const [page, turn] = useState(1);
  const query = useStaff<Page<Entry>>(`audit?page=${page}`);
  if (!query.data || query.error) return <Loading query={query} />;
  const labels: Record<string, string> = {
    role: "Доступ",
    bonus: "Начисление",
    support: "Обращение",
    review: "Сверка платежа",
    export: "Экспорт платежей",
    plans: "Тарифы",
    questions: "Каталог",
    gpt: "Медиум",
    tracking: "Ссылки",
  };
  return (
    <>
      <div className="desk-card">
        <h2>Изменения в кабинете</h2>
        {!query.data.items.length && (
          <p>
            Здесь будут записаны изменения ролей, тарифов, вопросов и другие
            действия команды.
          </p>
        )}
        {query.data.items.map((row) => (
          <div className="desk-entry" key={row.id}>
            <div className="desk-line">
              <strong>{labels[row.action]}</strong>
              <small>{when(row.date)}</small>
            </div>
            <span>
              {row.action === "role"
                ? row.detail
                    .split(" → ")
                    .map((k) => titles[k as Role])
                    .join(" → ")
                : row.detail}
            </span>
            <small>
              {titles[row.role]} · {row.actor}
              {row.target && ` → ID ${row.target}`}
            </small>
          </div>
        ))}
      </div>
      <Pager data={query.data} change={turn} />
    </>
  );
}

function Pricing({ desk }: { desk: Desk }) {
  const { plans, stars, base_prices, plans_version } = desk.me;
  const [proposal, set] = useState<typeof plans>();
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const raw = new FormData(e.currentTarget);
        const next = structuredClone(plans);
        for (const [key, v] of Object.entries(next)) {
          v.limit = Number(raw.get(key + "-limit"));
          v.rub = Number(raw.get(key + "-rub"));
          v.gpt_limit = Number(raw.get(key + "-gpt"));
          if (stars[key]) {
            v.stars = Number(raw.get(key + "-stars"));
            if (v.stars === base_prices[key]) delete v.stars;
          }
        }
        if (JSON.stringify(next) === JSON.stringify(plans))
          return desk.notify("Нет изменений.");
        set(next);
      }}
    >
      <p>
        Лимиты меняются для всех пользователей, в том числе действующих. Цены в
        Stars — для новых оплат. Включение продаж остаётся на сервере.
      </p>
      {desk.account.plans.FREE.unlimited_readings && (
        <p>
          На Free включён тестовый безлимит. Месячный лимит начнёт действовать
          после отключения тестового режима.
        </p>
      )}
      <fieldset disabled={!!proposal}>
        {Object.entries(plans).map(([key, v]) => (
          <div className="desk-card price-row" key={key}>
            <div>
              <strong>{key}</strong>
              <small>{key === "FREE" ? "в месяц" : "в день"}</small>
            </div>
            <label>
              Обычные
              {key === "UNLIMITED" ? (
                <strong>Безлимит</strong>
              ) : (
                <input
                  type="number"
                  name={key + "-limit"}
                  required
                  min={0}
                  max={1000000}
                  defaultValue={v.limit}
                />
              )}
            </label>
            <label>
              Медиум
              <input
                type="number"
                name={key + "-gpt"}
                required
                min={0}
                max={key === "UNLIMITED" ? 100 : 0}
                readOnly={key !== "UNLIMITED"}
                defaultValue={v.gpt_limit}
              />
            </label>
            <label>
              Цена ★
              <input
                type="number"
                name={key + "-stars"}
                min={1}
                max={1000000}
                required
                disabled={!stars[key]}
                defaultValue={stars[key]}
                placeholder="Выкл."
              />
            </label>
            <label>
              Ориентир ₽
              <input
                type="number"
                name={key + "-rub"}
                min={0}
                max={1000000}
                required
                readOnly={key === "FREE"}
                defaultValue={v.rub}
              />
            </label>
          </div>
        ))}
      </fieldset>
      {proposal ? (
        <div className="desk-confirm">
          <strong>Применить новые условия?</strong>
          {Object.entries(proposal)
            .filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(plans[k]))
            .map(([k, v]) => (
              <p key={k}>
                {k} · Обычные: {k === "UNLIMITED" ? "безлимит" : v.limit} ·
                Медиум: {v.gpt_limit} · {v.rub} ₽{" "}
                {stars[k] ? `· ${v.stars ?? base_prices[k]} ★` : ""}
              </p>
            ))}
          <div className="actions">
            <button
              type="button"
              className="secondary"
              onClick={() => set(undefined)}
            >
              Отмена
            </button>
            <button
              type="button"
              className="primary"
              onClick={() =>
                desk.change(
                  "plans?version=" + plans_version,
                  proposal,
                  "Условия обновлены",
                )
              }
            >
              Применить
            </button>
          </div>
        </div>
      ) : (
        <button className="primary">Проверить изменения</button>
      )}
    </form>
  );
}

function Catalog({ desk }: { desk: Desk }) {
  const { questions, questions_version } = desk.me;
  const [group, select] = useState(Object.keys(questions)[0]);
  const [text, edit] = useState(questions[group].join("\n"));
  const [label, name] = useState("");
  const [review, ask] = useState(false);
  const list = text
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
  const linked = list.filter((s) =>
    desk.account.book_questions.includes(s),
  ).length;
  const removed = (questions[group] || []).filter(
    (s) => desk.account.book_questions.includes(s) && !list.includes(s),
  );
  return (
    <div className="desk-card">
      <h2>Редактор вопросов</h2>
      <label>
        Категория
        <select
          value={group}
          onChange={(e) => {
            const key = e.target.value;
            select(key);
            edit((questions[key] || []).join("\n"));
            ask(false);
          }}
        >
          {Object.keys(questions).map((k) => (
            <option key={k}>{k}</option>
          ))}
          <option value="">+ Новая категория</option>
        </select>
      </label>
      {!group && (
        <label>
          Название
          <input
            maxLength={100}
            value={label}
            onChange={(e) => {
              name(e.target.value);
              ask(false);
            }}
          />
        </label>
      )}
      <label>
        По одному вопросу на строку
        <textarea
          rows={11}
          value={text}
          onChange={(e) => {
            edit(e.target.value);
            ask(false);
          }}
        />
      </label>
      <small>
        Вопросов: {list.length} · С авторским текстом: {linked}. Изменение
        формулировки может разорвать связь с книгой. Готовые результаты
        сохранятся.
      </small>
      {!!removed.length && (
        <p className="gold">
          Пропадут из этой категории: {removed.join(" · ")}
        </p>
      )}
      {review ? (
        <div className="desk-confirm">
          <p>Опубликовать изменения для всех пользователей?</p>
          <div className="actions">
            <button className="secondary" onClick={() => ask(false)}>
              Отмена
            </button>
            <button
              className="primary"
              onClick={() =>
                desk.change(
                  "questions?version=" + questions_version,
                  { ...questions, [group || label.trim()]: list },
                  "Каталог обновлён",
                )
              }
            >
              Опубликовать
            </button>
          </div>
        </div>
      ) : (
        <button
          className="secondary full"
          disabled={!list.length || (!group && !label.trim())}
          onClick={() => {
            if (!group && Object.hasOwn(questions, label.trim()))
              return desk.notify("Такая категория уже есть.");
            if (new Set(list).size !== list.length)
              return desk.notify("Вопросы в категории не должны повторяться.");
            ask(true);
          }}
        >
          Сохранить вопросы
        </button>
      )}
    </div>
  );
}
function Links({ desk }: { desk: Desk }) {
  const [url, show] = useState("");
  return (
    <form
      className="desk-card"
      onSubmit={(e) => {
        e.preventDefault();
        const data = Object.fromEntries(new FormData(e.currentTarget));
        desk.run(
          async () => show(await api<string>("admin/track", "POST", data)),
          false,
        );
      }}
    >
      <h2>Ссылка для одного перехода</h2>
      <p>
        Первый запуск бота по ссылке связывает клиента с этим кликом. Передача
        lead и sale требует настроенного Keitaro.
      </p>
      <label>
        Идентификатор клика
        <input
          name="subid"
          required
          maxLength={128}
          placeholder="subid"
          onChange={() => show("")}
        />
      </label>
      <button className="secondary full">Создать ссылку</button>
      {url && (
        <>
          <p>{url}</p>
          <button
            className="desk-text"
            type="button"
            onClick={() =>
              desk.run(async () => {
                await copy(url);
                desk.notify("Ссылка скопирована");
              }, false)
            }
          >
            <Copy />
            Копировать
          </button>
        </>
      )}
    </form>
  );
}

export default function Office({
  m,
  run,
  notify,
  close,
}: {
  m: Account;
  run: Run;
  notify: (v: string) => void;
  close: () => void;
}) {
  const client = useQueryClient();
  const state = useStaff<Workspace>("");
  const [view, move] = useState<Destination>();
  const me = state.data;
  if (!me || state.error)
    return (
      <>
        <button className="desk-text" onClick={close}>
          <ArrowLeft />В профиль
        </button>
        <Loading query={state} />
      </>
    );
  const areas = (Object.keys(sections) as Area[]).filter((k) =>
    me.permissions.includes(k),
  );
  const area = view && areas.includes(view.area) ? view.area : areas[0];
  const Icon = icons[area];
  const desk: Desk = {
    me,
    account: m,
    notify,
    run,
    go: (to) => {
      notify("");
      move(to);
      window.scrollTo(0, 0);
    },
    change: (path, body, success, method = "PUT", after) =>
      run(
        async () => {
          await api("admin/" + path, method, body);
          after?.();
          await client.invalidateQueries({ queryKey: ["office"] });
          notify(success);
        },
        /^(questions|plans|gpt)/.test(path),
      ),
  };
  return (
    <div className="office">
      <div className="desk-top">
        <button className="desk-text" onClick={close}>
          <ArrowLeft />В профиль
        </button>
        <div className="desk-line">
          {m.test && <span className="desk-chip">Демо</span>}
          <span className="desk-role">
            <ShieldCheck />
            {titles[me.role]}
          </span>
        </div>
      </div>
      <div className="desk-layout">
        <aside>
          <div className="desk-wordmark">
            <Orbit />
            {m.brand}
          </div>
          <small>Кабинет команды</small>
          <div className="desk-side">
            {areas.map((k) => {
              const Glyph = icons[k];
              return (
                <button
                  key={k}
                  aria-current={k === area ? "page" : undefined}
                  onClick={() => desk.go({ area: k })}
                >
                  <Glyph />
                  {sections[k]}
                </button>
              );
            })}
          </div>
          <div className="desk-menu">
            <Icon />
            <select
              aria-label="Раздел кабинета"
              value={area}
              onChange={(e) => desk.go({ area: e.target.value as Area })}
            >
              {areas.map((k) => (
                <option key={k} value={k}>
                  {sections[k]}
                </option>
              ))}
            </select>
            <ChevronDown />
          </div>
        </aside>
        <div className="desk-main" key={`${area}:${view?.uid || 0}:${me.role}`}>
          <div className="desk-line desk-heading">
            <div>
              <h1>{sections[area]}</h1>
              <small>
                {m.test ? "Локальное демо · без продаж" : "Данные кабинета"} ·
                UTC
              </small>
            </div>
            <button
              className="desk-text refresh"
              aria-label="Обновить кабинет"
              disabled={state.isFetching}
              onClick={() => client.invalidateQueries({ queryKey: ["office"] })}
            >
              <RefreshCw />
              Обновить
            </button>
          </div>
          {area === "analytics" && <Dashboard desk={desk} />}
          {area === "users" && <Customers desk={desk} uid={view?.uid} />}
          {area === "billing" && <Billing desk={desk} uid={view?.uid} />}
          {area === "team" && <Team desk={desk} uid={view?.uid} />}
          {area === "support" && <Inbox desk={desk} uid={view?.uid} />}
          {area === "plans" && <Pricing desk={desk} key={me.plans_version} />}
          {area === "content" && (
            <Catalog desk={desk} key={me.questions_version} />
          )}
          {area === "tracking" && <Links desk={desk} />}
          {area === "gpt" && (
            <Meter
              data={me.gpt}
              change={(paused) =>
                desk.change(
                  "gpt",
                  { paused },
                  paused
                    ? "Запросы Медиуму остановлены"
                    : "Пауза снята. Лимиты продолжают действовать.",
                )
              }
            />
          )}
          {area === "audit" && <Audit />}
        </div>
      </div>
    </div>
  );
}
