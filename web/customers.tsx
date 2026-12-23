import React, { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  ChevronRight,
  Copy,
  Download,
  Gift,
  ReceiptText,
  Search,
  ShieldCheck,
  UserRoundPlus,
} from "lucide-react";
import { api, copy, requestKey } from "./client";
import {
  Desk,
  Facts,
  Loading,
  Page,
  Pager,
  Role,
  number,
  params,
  sections,
  titles,
  today,
  usd,
  useStaff,
  when,
} from "./staff";

interface Identity {
  uid: number;
  name: string;
  username: string;
}
interface Access {
  role: Role | null;
  version: number;
  updated?: string;
}
interface Customer extends Identity {
  joined: string;
  plan: string;
  expires: string | null;
  last: string | null;
  readings: number;
  gpt: number;
  payments: number;
  gross: number;
  refunds: number;
  reviews: number;
  cost: number;
}
interface Profile extends Customer {
  unlimited_readings: boolean;
  funds: { plan: number; bonus: number; purchased: number };
  quota: { paid: boolean; left: number; limit: number };
  can_credit?: boolean;
  credits?: { date: string; reason: string; amount: number }[];
  access?: Access;
  service?: {
    setup: string;
    language: string;
    zone: string;
    source: string;
    reminders: boolean;
  };
}
function Person({ row }: { row: Identity }) {
  return (
    <span className="desk-person">
      <strong>{row.name || "Без имени"}</strong>
      <small>
        {row.username && `@${row.username} · `}
        {row.uid}
      </small>
    </span>
  );
}
function PlanSelect({ desk, plan }: { desk: Desk; plan: string }) {
  return (
    <label>
      Тариф
      <select name="plan" defaultValue={plan}>
        <option value="">Все тарифы</option>
        {Object.keys(desk.account.plans).map((k) => (
          <option key={k}>{k}</option>
        ))}
      </select>
    </label>
  );
}

function CreditForm({ user, desk }: { user: Profile; desk: Desk }) {
  const [credit, prepare] = useState<{
    key: string;
    amount: number;
    reason: string;
  }>();
  if (credit)
    return (
      <div className="desk-confirm">
        <strong>Начислить {credit.amount} обычных запросов?</strong>
        <p>
          ID {user.uid} · {credit.reason}
        </p>
        <div className="actions">
          <button className="secondary" onClick={() => prepare(undefined)}>
            Отмена
          </button>
          <button
            className="primary"
            onClick={() =>
              desk.change(
                `users/${user.uid}/bonus`,
                credit,
                "Бонус начислен",
                "POST",
                () => prepare(undefined),
              )
            }
          >
            Начислить
          </button>
        </div>
      </div>
    );
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        const reason = String(form.get("reason")).trim();
        if (reason.length < 3)
          return desk.notify("Укажите причину начисления.");
        prepare({
          amount: Number(form.get("amount")),
          reason,
          key: requestKey(),
        });
      }}
    >
      <div className="desk-tools">
        <label>
          Бонусы
          <input
            type="number"
            min="1"
            max="100"
            required
            name="amount"
            defaultValue={1}
          />
        </label>
        <label className="desk-grow">
          Причина
          <input
            name="reason"
            required
            minLength={3}
            maxLength={180}
            placeholder="Например, сбой при открытии"
          />
        </label>
        <button className="secondary">
          <Gift />
          Проверить
        </button>
      </div>
      <small>
        Бонусы не меняют тариф и не дают доступа к платным ответам Медиума.
      </small>
    </form>
  );
}
function CustomerCard({
  desk,
  uid,
  back,
}: {
  desk: Desk;
  uid: number;
  back: () => void;
}) {
  const info = useStaff<Profile>("users/" + uid);
  const u = info.data;
  return (
    <>
      <button className="desk-text" onClick={back}>
        <ArrowLeft />К списку пользователей
      </button>
      {!u || info.error ? (
        <Loading query={info} />
      ) : (
        <>
          <div className="desk-card desk-line desk-person-head">
            <Person row={u} />
            <button
              className="desk-text"
              onClick={() =>
                desk.run(async () => {
                  await copy(String(uid));
                  desk.notify("ID скопирован");
                }, false)
              }
            >
              <Copy />
              Скопировать ID
            </button>
          </div>
          <div className="desk-pair">
            <div className="desk-card">
              <h2>Доступ · {u.plan}</h2>
              <Facts
                rows={[
                  ["Регистрация", when(u.joined)],
                  ["Последняя практика", when(u.last)],
                  ["Тариф до", when(u.expires)],
                  ["Результаты / ответы Медиума", `${u.readings} / ${u.gpt}`],
                  [
                    "Остаток по тарифу",
                    u.unlimited_readings ? "Безлимит" : number(u.funds.plan),
                  ],
                  [
                    "Бонусы / купленные",
                    `${u.funds.bonus} / ${u.funds.purchased}`,
                  ],
                  [
                    "Остаток Медиума",
                    u.quota.paid
                      ? `${u.quota.left} из ${u.quota.limit}`
                      : "Нет подтверждения",
                  ],
                ]}
              />
              {u.service && (
                <button
                  className="desk-text"
                  onClick={() => desk.go({ area: "support", uid })}
                >
                  Все обращения
                  <ArrowUpRight />
                </button>
              )}
              {u.access && (
                <button
                  className="secondary full"
                  onClick={() => desk.go({ area: "team", uid })}
                >
                  <ShieldCheck />
                  {u.access.role
                    ? titles[u.access.role]
                    : "Назначить сотрудником"}
                </button>
              )}
            </div>
            {desk.me.permissions.includes("billing") && (
              <div className="desk-card">
                <h2>Платежи за всё время</h2>
                <Facts
                  rows={[
                    ["Количество оплат", number(u.payments)],
                    ["Получено", `${number(u.gross)} ★`],
                    ["Возвращено", `${number(u.refunds)} ★`],
                    ["Итого", `${number(u.gross - u.refunds)} ★`],
                    ["Операции на сверке", number(u.reviews)],
                    ["Медиум с резервами", usd(u.cost)],
                  ]}
                />
                <button
                  className="secondary full"
                  onClick={() => desk.go({ area: "billing", uid })}
                >
                  <ReceiptText />
                  Все операции
                </button>
              </div>
            )}
          </div>
          {u.service && (
            <details className="desk-card">
              <summary>Настройки клиента</summary>
              <Facts
                rows={[
                  ["Анкета", u.service.setup],
                  ["Часовой пояс", u.service.zone],
                  [
                    "Язык Медиума",
                    desk.account.profile_options.language[u.service.language] ||
                      "Не задан",
                  ],
                  [
                    "Напоминания",
                    u.service.reminders ? "Включены" : "Выключены",
                  ],
                  ["Источник", u.service.source],
                ]}
              />
            </details>
          )}
          {u.can_credit && (
            <div className="desk-card">
              <h2>Начислить бонусы</h2>
              <CreditForm user={u} desk={desk} />
              {u.credits?.map((v, i) => (
                <div className="desk-entry" key={i}>
                  <small>
                    {when(v.date)} · +{v.amount}
                  </small>
                  {v.reason}
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </>
  );
}
export function Customers({ desk, uid }: { desk: Desk; uid?: number }) {
  const [selected, open] = useState(uid);
  const [filter, set] = useState({ q: "", plan: "", page: 1 });
  const [query, setQuery] = useState("");
  const result = useStaff<Page<Customer>>("users?" + params(filter));
  const money = desk.me.permissions.includes("billing");
  useEffect(() => {
    const timer = setTimeout(
      () => set((prev) => ({ ...prev, q: query.trim(), page: 1 })),
      350,
    );
    return () => clearTimeout(timer);
  }, [query]);
  if (selected)
    return (
      <CustomerCard desk={desk} uid={selected} back={() => open(undefined)} />
    );
  return (
    <>
      <form
        className="desk-tools"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          setQuery(String(f.get("q")).trim());
          set({
            q: String(f.get("q")).trim(),
            plan: String(f.get("plan")),
            page: 1,
          });
        }}
      >
        <label className="desk-grow">
          Поиск
          <input
            type="search"
            name="q"
            maxLength={64}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Telegram ID, @username или имя"
          />
        </label>
        <PlanSelect desk={desk} plan={filter.plan} />
        <button className="secondary">
          <Search />
          Найти
        </button>
        <button
          type="reset"
          className="desk-text"
          onClick={() => {
            setQuery("");
            set({ q: "", plan: "", page: 1 });
          }}
        >
          Сбросить
        </button>
      </form>
      {!result.data || result.error ? (
        <Loading query={result} />
      ) : (
        <>
          <div className="desk-card desk-list">
            <small>Найдено: {number(result.data.total)} · Сначала новые</small>
            <div
              className={`desk-line-item people head ${money ? "with-money" : ""}`}
            >
              <span>Пользователь</span>
              <span>Тариф</span>
              <span>Результаты</span>
              {money && <span>Итого</span>}
            </div>
            {!result.data.items.length && (
              <p>Пользователей с такими данными нет.</p>
            )}
            {result.data.items.map((u) => (
              <button
                key={u.uid}
                className={`desk-line-item people ${money ? "with-money" : ""}`}
                onClick={() => open(u.uid)}
              >
                <Person row={u} />
                <span className="desk-chip">{u.plan}</span>
                <span className="usage">
                  {u.readings}
                  <small>{u.gpt} · Медиум</small>
                </span>
                {money && (
                  <span className="desk-net">
                    {number(u.gross - u.refunds)} ★
                  </span>
                )}
                <ChevronRight />
              </button>
            ))}
          </div>
          <Pager
            data={result.data}
            change={(page) => set({ ...filter, page })}
          />
        </>
      )}
    </>
  );
}

const states = {
  paid: "Оплата",
  renewal: "Продление",
  refund: "Возврат",
  review: "На сверке",
  checked: "Сверка завершена",
  failed: "Счёт отклонён",
  invoice: "Счёт открыт",
  expired: "Счёт истёк",
};
interface Transaction {
  id: number;
  uid: number;
  date: string;
  status: keyof typeof states;
  kind: string;
  plan: string | null;
  stars: number;
  currency: string;
  charge: string;
  expires: string | null;
  failure: string | null;
  review: { state: string; comment: string; version: number } | null;
}
interface Ledger extends Page<Transaction> {
  gross: number;
  refunds: number;
  reviews: number;
}
export function Billing({ desk, uid }: { desk: Desk; uid?: number }) {
  const empty = { uid: "", plan: "", kind: "", start: "", end: "" };
  const [filters, filter] = useState({ ...empty, uid: uid ? String(uid) : "" });
  const [page, change] = useState(1);
  const query = params(filters);
  const result = useStaff<Ledger>("billing?" + params({ ...filters, page }));
  const ledger = result.data;
  function exportCsv() {
    desk.run(async () => {
      const file = await api<Blob>("admin/billing.csv?" + query);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(file);
      link.download = `arcana-stars-${today()}.csv`;
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    }, false);
  }
  return (
    <>
      <form
        key={query}
        className="desk-tools"
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          filter({
            uid: String(f.get("uid")).trim(),
            plan: String(f.get("plan")),
            kind: String(f.get("kind")),
            start: String(f.get("start")),
            end: String(f.get("end")),
          });
          change(1);
        }}
      >
        <label>
          Telegram ID
          <input
            name="uid"
            inputMode="numeric"
            pattern="[0-9]*"
            maxLength={16}
            defaultValue={filters.uid}
            placeholder="Все"
          />
        </label>
        <label>
          Операции
          <select name="kind" defaultValue={filters.kind}>
            <option value="">Все операции</option>
            <option value="paid">Все оплаты</option>
            <option value="renewal">Продления</option>
            <option value="refund">Возвраты</option>
            <option value="review">На сверке</option>
            <option value="checked">Сверка завершена</option>
            <option value="failed">Ошибки счёта</option>
            <option value="invoice">Неоплаченные счета</option>
          </select>
        </label>
        <label>
          Тариф
          <select name="plan" defaultValue={filters.plan}>
            <option value="">Все тарифы</option>
            {Object.keys(desk.account.plans)
              .filter((k) => k !== "FREE")
              .map((k) => (
                <option key={k}>{k}</option>
              ))}
          </select>
        </label>
        <label>
          С
          <input
            type="date"
            name="start"
            defaultValue={filters.start}
            max={today()}
          />
        </label>
        <label>
          По
          <input
            type="date"
            name="end"
            defaultValue={filters.end}
            max={today()}
          />
        </label>
        <button className="secondary">Применить</button>
        <button
          type="reset"
          className="desk-text"
          onClick={() => {
            filter(empty);
            change(1);
          }}
        >
          Сбросить
        </button>
      </form>
      {!ledger || result.error ? (
        <Loading query={result} />
      ) : (
        <>
          <div className="desk-kpis">
            {(
              [
                ["Получено", ledger.gross],
                ["Возвраты", ledger.refunds],
                ["Итого", ledger.gross - ledger.refunds],
                ["На сверке", ledger.reviews],
              ] as const
            ).map(([label, n]) => (
              <div key={label}>
                <small>{label}</small>
                <strong>
                  {number(n)}
                  {label !== "На сверке" && " ★"}
                </strong>
              </div>
            ))}
          </div>
          <small>
            Итого — оплаты минус возвраты до комиссий. Счета и операции на
            сверке в сумму не входят. Возвраты проводятся через Telegram.
          </small>
          <div className="desk-card desk-list">
            <div className="desk-line">
              <h2>Операции · {number(ledger.total)}</h2>
              {desk.me.permissions.includes("export") && (
                <button
                  className="desk-text"
                  disabled={!ledger.total}
                  onClick={exportCsv}
                >
                  <Download />
                  Скачать CSV
                </button>
              )}
            </div>
            {!ledger.total && <p>За выбранный период операций нет.</p>}
            {ledger.items.map((row) => {
              const sign =
                row.status === "refund"
                  ? "−"
                  : ["paid", "renewal"].includes(row.status)
                    ? "+"
                    : "";
              const status =
                row.status === "review"
                  ? row.kind === "refund_review"
                    ? "Возврат на сверке"
                    : "Оплата на сверке"
                  : row.failure === "link"
                    ? "Ошибка создания"
                    : states[row.status];
              return (
                <details key={row.id} className="ledger-item">
                  <summary className="desk-line-item">
                    <span>
                      №{row.id}
                      <small>{when(row.date)}</small>
                    </span>
                    <span>
                      {row.plan || "Без тарифа"}
                      <small>ID {row.uid}</small>
                    </span>
                    <span className={`desk-chip ${row.status}`}>{status}</span>
                    <b>
                      {sign}
                      {number(row.stars)}{" "}
                      {row.currency === "XTR" ? "★" : row.currency}
                    </b>
                    <ChevronRight />
                  </summary>
                  {row.charge && (
                    <small>ID платежа Telegram · {row.charge}</small>
                  )}
                  {row.expires && (
                    <small>Срок по квитанции до {when(row.expires)} UTC</small>
                  )}
                  {row.review && (
                    <form
                      key={row.review.version}
                      onSubmit={(e) => {
                        e.preventDefault();
                        const data = new FormData(e.currentTarget);
                        desk.change(
                          `billing/${row.id}/review`,
                          {
                            state: data.get("state"),
                            comment: data.get("comment"),
                            version: row.review!.version,
                          },
                          "Отметка сохранена. Платёж не менялся.",
                        );
                      }}
                    >
                      <p>
                        Сверьте{" "}
                        {row.kind === "refund_review" ? "возврат" : "оплату"} с
                        квитанцией Telegram. Запись здесь не меняет баланс,
                        доступ к Медиуму или статус денег.
                      </p>
                      <label>
                        Ход сверки
                        <select name="state" defaultValue={row.review.state}>
                          <option value="open">Новая</option>
                          <option value="working">В работе</option>
                          <option value="closed">Завершена</option>
                        </select>
                      </label>
                      <label>
                        Итог сверки
                        <textarea
                          rows={2}
                          name="comment"
                          maxLength={600}
                          defaultValue={row.review.comment}
                        />
                      </label>
                      <button className="secondary">Сохранить отметку</button>
                    </form>
                  )}
                  <button
                    className="desk-text"
                    onClick={() => desk.go({ area: "users", uid: row.uid })}
                  >
                    Карточка пользователя
                    <ArrowUpRight />
                  </button>
                </details>
              );
            })}
          </div>
          <Pager data={ledger} change={change} />
        </>
      )}
    </>
  );
}

interface TeamData {
  roles: Record<Role, Array<keyof typeof sections | "bonus" | "export">>;
  members: (Identity & Access)[];
}
function RoleEditor({
  desk,
  uid,
  roles,
  close,
}: {
  desk: Desk;
  uid: number;
  roles: TeamData["roles"];
  close: () => void;
}) {
  const user = useStaff<Profile>("users/" + uid);
  const [choice, select] = useState<Role>();
  const [confirm, ask] = useState(false);
  const profile = user.data;
  if (!profile?.access || user.error) return <Loading query={user} />;
  const { role, version } = profile.access;
  const selected = choice || role || "analyst";
  const rights = roles[selected] || [];
  return (
    <div className="desk-card select-role">
      <Person row={profile} />
      <small>Сейчас: {role ? titles[role] : "Без доступа"}</small>
      {role === "owner" ? (
        <p>Владелец задаётся на сервере и не меняется в кабинете.</p>
      ) : (
        <>
          <label>
            Новая роль
            <select
              value={selected}
              disabled={confirm}
              onChange={(e) => select(e.target.value as Role)}
            >
              {Object.keys(roles)
                .filter((k) => k !== "owner")
                .map((k) => (
                  <option key={k} value={k}>
                    {titles[k as Role]}
                  </option>
                ))}
              {role && <option value="revoked">Отозвать доступ</option>}
            </select>
          </label>
          <p>
            {selected === "revoked"
              ? "Пользователь сохранит обычный профиль, но потеряет доступ ко всем разделам управления."
              : `Доступ: ${rights.map((k) => (k === "bonus" ? "начисление бонусов" : k === "export" ? "экспорт CSV" : sections[k])).join(", ")}.`}
          </p>
          {confirm ? (
            <div className="desk-confirm">
              <strong>
                {selected === "revoked"
                  ? "Отозвать доступ"
                  : `Назначить роль «${titles[selected]}»`}{" "}
                для ID {uid}?
              </strong>
              <div className="actions">
                <button className="secondary" onClick={() => ask(false)}>
                  Отмена
                </button>
                <button
                  className="primary"
                  onClick={() =>
                    desk.change(
                      "team/" + uid,
                      { role: selected, version },
                      selected === "revoked"
                        ? "Доступ отозван"
                        : "Права обновлены",
                      "PUT",
                      close,
                    )
                  }
                >
                  Подтвердить
                </button>
              </div>
            </div>
          ) : (
            <button
              className="primary"
              disabled={selected === role}
              onClick={() => ask(true)}
            >
              {selected === "revoked"
                ? "Отозвать доступ"
                : role
                  ? "Изменить роль"
                  : "Предоставить доступ"}
            </button>
          )}
        </>
      )}
    </div>
  );
}
export function Team({ desk, uid }: { desk: Desk; uid?: number }) {
  const team = useStaff<TeamData>("team");
  const [edit, choose] = useState(uid);
  const [id, enter] = useState(uid ? String(uid) : "");
  function open(uid?: number) {
    choose(uid);
    enter(uid ? String(uid) : "");
    window.scrollTo(0, 0);
  }
  if (!team.data || team.error) return <Loading query={team} />;
  return (
    <>
      <div className="desk-card">
        <h2>
          <ShieldCheck />
          Доступ через Telegram
        </h2>
        <p>
          Попросите сотрудника открыть бота и скопировать ID из профиля. Сверьте
          цифры с ним лично. После назначения у него появится раздел
          «Управление» в профиле.
        </p>
        <form
          className="desk-tools"
          onSubmit={(e) => {
            e.preventDefault();
            const n = Number(id);
            if (!Number.isSafeInteger(n) || n <= 0)
              return desk.notify("Проверьте Telegram ID");
            open(n);
          }}
        >
          <label className="desk-grow">
            Telegram ID сотрудника
            <input
              value={id}
              onChange={(e) => {
                enter(e.target.value);
                choose(undefined);
              }}
              placeholder="Числовой ID"
              inputMode="numeric"
              pattern="[0-9]+"
              maxLength={16}
              required
            />
          </label>
          <button className="secondary">
            <UserRoundPlus />
            Найти сотрудника
          </button>
        </form>
        <small>
          Только владелец назначает роли, меняет тарифы, управляет паузой
          Медиума и видит журнал действий. Сотрудникам не открываются личные
          расклады и дневники.
        </small>
      </div>
      {edit && (
        <RoleEditor
          key={edit}
          desk={desk}
          uid={edit}
          roles={team.data.roles}
          close={() => open()}
        />
      )}
      <div className="desk-card desk-list">
        <h2>Сотрудники · {team.data.members.length}</h2>
        {team.data.members.map((person) => (
          <button
            key={person.uid}
            className="desk-line-item staff-row"
            disabled={person.role === "owner"}
            onClick={() => open(person.uid)}
          >
            <Person row={person} />
            <span className="desk-chip">{titles[person.role!]}</span>
            {person.role === "owner" ? <ShieldCheck /> : <ChevronRight />}
          </button>
        ))}
      </div>
    </>
  );
}
