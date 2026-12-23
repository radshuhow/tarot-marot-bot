import React, { useState } from "react";
import {
  Activity,
  ArrowUpRight,
  CalendarDays,
  Layers3,
  Sparkles,
  UserRoundPlus,
  Wallet,
} from "lucide-react";
import {
  Desk,
  Facts,
  Loading,
  Page,
  number,
  params,
  rate,
  today,
  usd,
  useStaff,
} from "./staff";

const metrics = {
  net: ["После возвратов", Wallet],
  active: ["Активные", Activity],
  new: ["Новые", UserRoundPlus],
  readings: ["Результаты", Layers3],
  gpt: ["Ответы Медиума", Sparkles],
} as const;
type Metric = keyof typeof metrics;
type Day = Record<Metric, number> & {
  day: string;
  gross: number;
  refunds: number;
};
interface Report {
  start: string;
  end: string;
  daily: Day[];
  current: {
    users: number;
    subscribers: number;
    passes: number;
    dau: number;
    wau: number;
    mau: number;
    today: number;
    month: number;
  };
  totals: Omit<Day, "day"> & {
    sales: number;
    payers: number;
    converted: number;
    repeat: number;
    reviews: number;
    declines: number;
    base: number;
    cost: number;
    failures: number;
  };
  retention: { day: number; eligible: number; returned: number }[];
  plans: Record<string, number>;
  sources: Record<string, number>;
  languages: Record<string, number>;
  spreads: Record<string, number>;
}
const presets = [
  ["Сегодня", 0, 0],
  ["Вчера", 1, 1],
  ["7 дней", 6, 0],
  ["30 дней", 29, 0],
  ["90 дней", 89, 0],
] as const;
const dayLabel = (value: string) =>
  new Date(value + "T12:00:00Z").toLocaleDateString("ru", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
const cash = (n: number) => `${number(n)} ★`;

function Timeline({ daily, metric }: { daily: Day[]; metric: Metric }) {
  const [index, set] = useState(daily.length - 1);
  const values = daily.map((r) => r[metric]);
  const min = Math.min(0, ...values),
    max = Math.max(...values, 0);
  const span = max - min || 1;
  const x = (i: number) =>
    daily.length === 1 ? 50 : (100 * i) / (daily.length - 1);
  const y = (n: number) => (max === min ? 92 : 8 + (84 * (max - n)) / span);
  const position = values
    .map((n, i) => `${x(i) * 7.2},${y(n) * 1.8}`)
    .join(" ");
  const current = daily[index];
  const unit = metric === "net" ? cash : number;
  return (
    <div className="desk-card chart">
      <div className="desk-line">
        <h2>{metrics[metric][0]}</h2>
        <span className="desk-chip">
          {dayLabel(current.day)} · {unit(current[metric])}
        </span>
      </div>
      <div className="chart-plot">
        <svg
          viewBox="0 0 720 180"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id="chartFill" x2="0" y2="1">
              <stop stopColor="#ffcf8b" stopOpacity=".28" />
              <stop offset="1" stopColor="#ffcf8b" stopOpacity=".015" />
            </linearGradient>
          </defs>
          {[8, 29, 50, 71, 92].map((v) => (
            <path
              key={v}
              d={`M0 ${v * 1.8} h720`}
              stroke="#d6caff20"
              strokeDasharray="4 4"
            />
          ))}
          {!!min && <path d={`M0 ${y(0) * 1.8} h720`} stroke="#efbc8570" />}
          {daily.length > 1 ? (
            <>
              <polygon
                points={`0,180 ${position} 720,180`}
                fill="url(#chartFill)"
              />
              <polyline
                points={position}
                fill="none"
                stroke="var(--foil)"
                strokeWidth="2.5"
                vectorEffect="non-scaling-stroke"
                strokeLinejoin="round"
              />
            </>
          ) : (
            <rect
              x="300"
              width="120"
              y={Math.min(y(0), y(values[0])) * 1.8}
              height={Math.abs(y(values[0]) - y(0)) * 1.8}
              fill="url(#chartFill)"
              rx="5"
            />
          )}
        </svg>
        <span className="plot-guide" style={{ left: `${x(index)}%` }}>
          <i style={{ top: `${y(values[index])}%` }} />
        </span>
        {daily.length > 1 && (
          <input
            type="range"
            aria-label="Показатель по дням"
            min={0}
            max={daily.length - 1}
            value={index}
            aria-valuetext={`${current.day}: ${unit(current[metric])}`}
            onChange={(e) => set(Number(e.target.value))}
            onPointerMove={(e) => {
              if (e.pointerType !== "mouse") return;
              const rect = e.currentTarget.getBoundingClientRect();
              set(
                Math.round(
                  Math.max(
                    0,
                    Math.min(1, (e.clientX - rect.left) / rect.width),
                  ) *
                    (daily.length - 1),
                ),
              );
            }}
          />
        )}
      </div>
      <div className="desk-line">
        <small>{dayLabel(daily[0].day)}</small>
        <small>{min === max ? "Нет изменений" : `Пик: ${unit(max)}`}</small>
        <small>{dayLabel(daily.at(-1)!.day)}</small>
      </div>
      <small className="chart-caption">
        {current.active} активных · {current.readings} результатов ·{" "}
        {current.gpt} · Медиум · {cash(current.net)}
      </small>
    </div>
  );
}

function Breakdown({
  title,
  data,
}: {
  title: string;
  data: Record<string, number>;
}) {
  const rows = Object.entries(data).sort((a, b) => b[1] - a[1]);
  const total = rows.reduce((sum, [, n]) => sum + n, 0);
  return (
    <div className="desk-card">
      <h2>{title}</h2>
      {rows.length === 0 && <small>За период нет данных</small>}
      {rows.map(([key, n]) => (
        <div className="desk-bar" key={key}>
          <div className="desk-line">
            <span>{key}</span>
            <b>{number(n)}</b>
          </div>
          <div>
            <i style={{ width: `${(n * 100) / total}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}

interface FoundUser {
  uid: number;
  name: string;
  username: string;
}

function UserMatches({ q, desk }: { q: string; desk: Desk }) {
  const result = useStaff<Page<FoundUser>>("users?" + params({ q }));
  if (!result.data || result.error) return <Loading query={result} />;
  if (!result.data.items.length)
    return <small>Пользователь не найден. Он должен был открыть бота.</small>;
  return (
    <div className="user-matches">
      {result.data.items.slice(0, 5).map((u) => (
        <button
          key={u.uid}
          className="desk-text"
          onClick={() => desk.go({ area: "users", uid: u.uid })}
        >
          {u.name || u.username || `ID ${u.uid}`}
          {u.username ? ` · @${u.username}` : ""}
        </button>
      ))}
      {result.data.total > 5 && (
        <button
          className="desk-text"
          onClick={() => desk.go({ area: "users" })}
        >
          Ещё {result.data.total - 5} · открыть список
        </button>
      )}
    </div>
  );
}

function UserLookup({ desk }: { desk: Desk }) {
  const [draft, setDraft] = useState("");
  const [q, setQ] = useState("");
  return (
    <div className="user-lookup">
      <form
        className="desk-tools"
        onSubmit={(e) => {
          e.preventDefault();
          setQ(draft.trim());
        }}
      >
        <label className="desk-grow">
          Найти пользователя
          <input
            type="search"
            maxLength={64}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Telegram ID, @username или имя"
          />
        </label>
        <button className="secondary">Найти</button>
      </form>
      {q && <UserMatches q={q} desk={desk} />}
    </div>
  );
}

function Summary({ data, desk }: { data: Report; desk: Desk }) {
  const [metric, select] = useState<Metric>("net");
  const [payout, set] = useState("");
  const { current: c, totals: t } = data;
  const revenue = (t.net * Number(payout.replace(",", "."))) / 1000;
  return (
    <>
      <div className="desk-metrics">
        {(Object.keys(metrics) as Metric[]).map((k) => {
          const [title, Icon] = metrics[k];
          return (
            <button
              key={k}
              onClick={() => select(k)}
              aria-pressed={metric === k}
            >
              <Icon />
              <span>{title}</span>
              <b>{k === "net" ? cash(t[k]) : number(t[k])}</b>
            </button>
          );
        })}
      </div>
      <div className="dash-chart">
        <Timeline
          key={`${metric}:${data.start}:${data.end}`}
          daily={data.daily}
          metric={metric}
        />
        <div className="desk-card desk-population">
          <div className="desk-line">
            <h2>Пользователи</h2>
            {desk.me.permissions.includes("users") && (
              <button
                className="desk-text"
                aria-label="Все пользователи"
                onClick={() => desk.go({ area: "users" })}
              >
                <ArrowUpRight />
              </button>
            )}
          </div>
          <b>{number(c.users)}</b>
          <small>Всего на данный момент</small>
          <Facts
            rows={[
              ["Подписки на 30 дней", number(c.subscribers)],
              ["Пропуска на 24 часа", number(c.passes)],
            ]}
          />
          <div className="desk-streak">
            {[
              ["День", c.dau],
              ["7 дней", c.wau],
              ["30 дней", c.mau],
            ].map(([label, v]) => (
              <div key={label}>
                <small>{label}</small>
                {number(Number(v))}
              </div>
            ))}
          </div>
          <small>Активные до сегодня включительно</small>
          {desk.me.permissions.includes("users") && <UserLookup desk={desk} />}
        </div>
      </div>
      <div className="dash-panels">
        <div className="desk-card">
          <div className="desk-line">
            <h2>Оборот Stars</h2>
            {desk.me.permissions.includes("billing") && (
              <button
                className="desk-text"
                onClick={() => desk.go({ area: "billing" })}
              >
                Реестр
                <ArrowUpRight />
              </button>
            )}
          </div>
          <Facts
            rows={[
              ["Оплаты", `${t.sales} · ${cash(t.gross)}`],
              ["Возвраты", cash(t.refunds)],
              ["На сверке", number(t.reviews)],
              ["Ошибки счёта", number(t.declines)],
              ["На пользователя", t.base ? cash(t.net / t.base) : "—"],
              ["На покупателя", t.payers ? cash(t.net / t.payers) : "—"],
              [
                "Сегодня / с начала месяца",
                `${cash(c.today)} / ${cash(c.month)}`,
              ],
            ]}
          />
        </div>
        <div className="desk-card">
          <h2>Конверсия</h2>
          <Facts
            rows={[
              ["Покупатели", number(t.payers)],
              ["Оплатили из новых", `${t.converted} / ${t.new}`],
              ["Доля новых с оплатой", rate(t.converted, t.new)],
              [
                "Покупали повторно",
                `${t.repeat} · ${rate(t.repeat, t.payers)}`,
              ],
              ["Расходы на Медиума с резервами", usd(t.cost)],
              ["Ошибки Медиума", number(t.failures)],
            ]}
          />
        </div>
        <div className="desk-card">
          <h2>Возврат в приложение</h2>
          <small>Из новых за выбранный период</small>
          <Facts
            rows={data.retention.map((r) => [
              `День ${r.day}`,
              r.eligible
                ? `${r.returned} из ${r.eligible} · ${rate(r.returned, r.eligible)}`
                : "Нет данных",
            ])}
          />
        </div>
        <Breakdown title="Практики" data={data.spreads} />
        <Breakdown title="Тарифы сейчас" data={data.plans} />
        <div className="desk-group">
          <Breakdown title="Источники новых" data={data.sources} />
          <Breakdown title="Языки новых" data={data.languages} />
        </div>
      </div>
      {desk.me.permissions.includes("billing") && (
        <details className="desk-card">
          <summary>Оценить доход после расходов на Медиума</summary>
          <label>
            Фактическая выплата в $ за 1 000 Stars после комиссий
            <input
              inputMode="decimal"
              placeholder="Укажите свой курс"
              value={payout}
              onChange={(e) => set(e.target.value)}
            />
          </label>
          {Number.isFinite(revenue) && Number(payout.replace(",", ".")) > 0 && (
            <Facts
              rows={[
                ["Выручка после возвратов", usd(revenue)],
                ["Медиум с резервами", usd(t.cost)],
                ["После Медиума", usd(revenue - t.cost)],
                [
                  "Маржа после Медиума",
                  revenue > 0 ? rate(revenue - t.cost, revenue) : "—",
                ],
              ]}
            />
          )}
          <small>
            Оценка за выбранный период до налогов, рекламы, сервера и поддержки.
            Курс не сохраняется.
          </small>
        </details>
      )}
      <details className="desk-card">
        <summary>Как считаются показатели</summary>
        <p>
          Время — UTC. Активный пользователь получил новый результат или ответ
          Медиума. Просмотр истории не считается. Разбор одной и той же записи с
          Медиумом не увеличивает число раскладов.
        </p>
        <p>
          После возвратов — сумма подтверждённых оплат за вычетом подтверждённых
          возвратов по дате операции, до комиссий. Спорные платежи, счета и
          расходы в долларах не входят. Делим эту сумму на всех
          зарегистрированных к концу периода или только на покупателей за
          период.
        </p>
        <p>
          Повторная покупка учитывает более ранние оплаты. Возврат в приложение
          — доля новых пользователей, получивших результат именно на указанный
          день после регистрации. Незавершённые дни исключены.
        </p>
      </details>
    </>
  );
}

export function Dashboard({ desk }: { desk: Desk }) {
  const [range, apply] = useState({ start: today(6), end: today() });
  const [preset, choose] = useState<string>("7 дней");
  const report = useStaff<Report>("analytics?" + params(range));
  return (
    <>
      <div className="desk-period">
        {presets.map(([label, a, b]) => (
          <button
            key={label}
            aria-pressed={label === preset}
            onClick={() => {
              choose(label);
              apply({ start: today(a), end: today(b) });
            }}
          >
            {label}
          </button>
        ))}
        <button aria-pressed={preset === "Даты"} onClick={() => choose("Даты")}>
          <CalendarDays />
          Даты
        </button>
      </div>
      {preset === "Даты" && (
        <form
          className="desk-tools"
          onSubmit={(e) => {
            e.preventDefault();
            const data = new FormData(e.currentTarget);
            apply({
              start: String(data.get("start")),
              end: String(data.get("end")),
            });
          }}
        >
          <label>
            С
            <input
              type="date"
              name="start"
              defaultValue={range.start}
              max={today()}
              required
            />
          </label>
          <label>
            По
            <input
              type="date"
              name="end"
              defaultValue={range.end}
              max={today()}
              required
            />
          </label>
          <button className="secondary">Применить</button>
        </form>
      )}
      {report.data && !report.error ? (
        <Summary data={report.data} desk={desk} />
      ) : (
        <Loading query={report} />
      )}
    </>
  );
}
