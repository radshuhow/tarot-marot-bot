import React, { useRef, useState } from "react";
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Layers3,
  LockKeyhole,
  Orbit,
  Search,
  Shuffle,
  Sparkles,
  Sun,
} from "lucide-react";
import { Account, Reading, dayLabel, haptic, requestKey } from "./client";
import { GptConsent, GptLink, gptTitle } from "./gpt";
import { CardAnswer, GuidedReading } from "./guide";

export const dailyCard = "Карта дня";
export const horoscope = "Гороскоп";
export const questions = "Задать вопрос";
const practices = [
  [questions, "Выберите тему и вытяните три карты", Layers3],
  [horoscope, "Тема дня и короткий совет", Sun],
  ["Нумерология", "Как применить число дня на практике", Orbit],
] as const;

export function locked(m: Account, spread: string) {
  return (
    ["FREE", "DAY", "BASIC"].includes(m.plan) &&
    !m.basic_spreads.includes(spread)
  );
}

function suggestion(m: Account) {
  const focus = m.profile.focus;
  if (!focus) return;
  let group = m.focuses[focus];
  let list = m.questions[group] || [];
  if (focus === "love") {
    if (m.profile.status === "После расставания" && m.questions[m.focuses.ex]) {
      group = m.focuses.ex;
      list = m.questions[group];
    } else if (m.profile.status === "Без отношений") {
      list = list.filter((q) => /встречу|привлечь|будущая любовь/.test(q));
    } else if (["В браке", "В отношениях"].includes(m.profile.status || "")) {
      list = list.filter((q) =>
        /наших отношений|эти отношения|наши отношения|чувствует/.test(q),
      );
    }
  }
  if (!list.length) return;
  const fresh = list.filter((q) => !m.history.some((r) => r.question === q));
  const options = fresh.length ? fresh : list;
  const editorial = options.filter((q) => m.book_questions.includes(q));
  const pool = editorial.length ? editorial : options;
  return {
    group,
    question: pool[Math.floor(Date.parse(m.today) / 86400000) % pool.length],
  };
}

export function Home({
  m,
  start,
  pick,
  plans,
}: {
  m: Account;
  start: (s: string) => void;
  pick: (q: string) => void;
  plans: () => void;
}) {
  const opened = m.daily[dailyCard]?.cards[0];
  const recommended = suggestion(m);
  return (
    <>
      {(m.profile.name || m.portrait) && (
        <div className="hello">
          <span>
            Здравствуйте{m.profile.name ? `, ${m.profile.name}` : ""}!
          </span>
          {m.portrait && (
            <small>
              {m.portrait.sign} · {m.portrait.element}
            </small>
          )}
        </div>
      )}
      <div className="home">
        <div className="hero">
          <div className="sky-art" aria-hidden="true" />
          <div className="date-line">{dayLabel(m.today, true)}</div>
          <button
            className="fan"
            aria-label="Карта дня"
            onClick={() => start(dailyCard)}
          >
            <img src="/back.svg" alt="" />
            <img src="/back.svg" alt="" />
            <img
              src={opened?.id != null ? `/cards/${opened.id}.svg` : "/back.svg"}
              alt=""
            />
            <i />
            <i />
            <i />
            <i />
          </button>
          <div className="hero-copy">
            <h1>{dailyCard}</h1>
            <p>
              {opened
                ? `${opened.name} · Ваш расклад сохранён`
                : "Одна карта — подсказка на сегодня"}
            </p>
            <button className="primary" onClick={() => start(dailyCard)}>
              <Sparkles />
              {opened ? "Открыть карту" : "Выбрать карту"}
            </button>
          </div>
        </div>
        <div className="practices">
          {recommended && (
            <button
              className="suggest"
              onClick={() => pick(recommended.question)}
            >
              <span>
                <small>Для вас · {recommended.group}</small>
                <strong>{recommended.question}</strong>
              </span>
              <ArrowRight />
            </button>
          )}
          <h2>Что вас интересует?</h2>
          <div className="practice-list">
            <GptLink m={m} open={() => start(gptTitle)} />
            {practices.map(([title, subtitle, Icon], i) => {
              const premium = i !== 0 && locked(m, title);
              return (
                <button
                  className={`practice p${i}`}
                  key={title}
                  onClick={() => start(title)}
                >
                  <span className="emblem">
                    <Icon />
                  </span>
                  <span>
                    <strong>
                      {title === questions ? "Расклад по теме" : title}
                    </strong>
                    <small>
                      {m.daily[title] ? "Перечитать бесплатно" : subtitle}
                    </small>
                  </span>
                  {premium ? (
                    <span className="tag">
                      <LockKeyhole size={12} /> Premium
                    </span>
                  ) : (
                    <ChevronRight />
                  )}
                </button>
              );
            })}
            <button className="practice" onClick={plans}>
              <span className="emblem">
                <Sparkles />
              </span>
              <span>
                <strong>Тарифы</strong>
                <small>Сравнить условия и выбрать подписку</small>
              </span>
              <ChevronRight />
            </button>
          </div>
        </div>
      </div>
    </>
  );
}

export function Questions({
  m,
  pick,
  gpt,
  filter,
  search,
  group,
  expand,
}: {
  m: Account;
  pick: (q: string) => void;
  gpt: () => void;
  filter: string;
  search: (v: string) => void;
  group: string;
  expand: (v: string) => void;
}) {
  const normalize = (s: string) => s.toLowerCase().replaceAll("ё", "е").trim();
  const query = normalize(filter);
  const groups = Object.entries(m.questions)
    .map(([title, list]) => ({
      title,
      items: list.filter(
        (q) => normalize(title).includes(query) || normalize(q).includes(query),
      ),
    }))
    .filter((g) => g.items.length);
  return (
    <>
      <div className="search">
        <Search />
        <input
          aria-label="Поиск вопросов"
          placeholder="Найти вопрос или тему"
          type="search"
          value={filter}
          onChange={(e) => search(e.target.value)}
        />
      </div>
      {!query && !group && <GptLink m={m} open={gpt} />}
      {!groups.length && (
        <p className="empty">Ничего не нашлось. Попробуйте другое слово.</p>
      )}
      {groups.map(({ title, items }) => {
        const open = !!query || group === title;
        return (
          <div className="group" key={title}>
            <button
              className="row"
              aria-expanded={open}
              onClick={() => {
                search("");
                expand(open && !query ? "" : title);
              }}
            >
              <strong>{title}</strong>
              <span className="count">{items.length}</span>
              <ChevronRight
                style={{ transform: open ? "rotate(90deg)" : "" }}
              />
            </button>
            {open && (
              <div className="options">
                {items.map((q) => (
                  <button key={q} onClick={() => pick(q)}>
                    {q}
                    <ChevronRight size={17} />
                  </button>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </>
  );
}

export interface Draft {
  question: string;
  spread: string;
  key: string;
  picks: number[];
  gpt: boolean;
  consent: boolean;
}
export function Deck({
  m,
  draft,
  update,
  submit,
  busy,
}: {
  m: Account;
  draft: Draft;
  update: (v: Draft) => void;
  submit: (draw: Draft) => void;
  busy: boolean;
}) {
  const { spread, question, picks, consent } = draft;
  const positions = m.spreads[spread];
  const n = positions.length;
  const daily = spread === dailyCard || spread === horoscope;
  const ai = draft.gpt;
  const [round, shuffle] = useState(0);
  const deck = useRef<HTMLDivElement>(null);
  function change(changes: Pick<Draft, "picks">) {
    const next = { ...draft, ...changes, consent: false, key: requestKey() };
    update(next);
    if (spread === dailyCard && next.picks.length === 1) submit(next);
  }
  function pick(i: number) {
    haptic();
    const next = picks.includes(i)
      ? picks.filter((j) => j !== i)
      : n === 1
        ? [i]
        : [...picks, i];
    if (next.length <= n) change({ picks: next });
  }
  function move(direction: number) {
    const el = deck.current;
    if (el) el.scrollBy({ left: direction * el.clientWidth * 0.82 });
  }
  return (
    <div className="picker">
      {question && <p className="quote">{question}</p>}
      {n ? (
        <>
          <div className="progress">
            <span aria-live="polite">
              {picks.length === n
                ? "Карты выбраны"
                : `Выберите: ${positions[picks.length]}`}
            </span>
            <b>
              {picks.length} из {n}
            </b>
          </div>
          <div
            className="deck"
            ref={deck}
            key={round}
            role="group"
            aria-label="Колода"
          >
            {Array.from({ length: 78 }, (_, i) => {
              const selected = picks.indexOf(i);
              return (
                <button
                  key={i}
                  aria-pressed={selected >= 0}
                  aria-label={`Карта ${i + 1}`}
                  disabled={n > 1 && picks.length === n && selected < 0}
                  style={{ animationDelay: `${Math.min(i, 6) * 42}ms` }}
                  onClick={() => pick(i)}
                >
                  <img src="/back.svg" alt="" draggable="false" />
                  {selected >= 0 && <b>{selected + 1}</b>}
                </button>
              );
            })}
          </div>
          <div className="deck-tools">
            <button aria-label="Листать влево" onClick={() => move(-1)}>
              <ChevronLeft />
            </button>
            <button
              onClick={() => {
                change({ picks: [] });
                shuffle(round + 1);
                haptic();
              }}
            >
              <Shuffle />
              Перемешать
            </button>
            <button aria-label="Листать вправо" onClick={() => move(1)}>
              <ChevronRight />
            </button>
          </div>
        </>
      ) : (
        <div className="panel">
          {spread === horoscope ? (
            <>
              <Sun className="astro" />
              <h2>{dayLabel(m.today, true)}</h2>
              <p>
                На что обратить внимание сегодня? Посмотрите свой гороскоп и
                совет на день.
                {!m.profile.birth &&
                  " Для совета по вашему знаку добавьте дату рождения в профиль."}
              </p>
            </>
          ) : (
            <>
              <Orbit className="astro" />
              <h2>Что означает ваше число дня?</h2>
              <p>
                Рассчитаем его по дате рождения и подскажем, на чём
                сосредоточиться сегодня.
              </p>
              <p>
                Ваша дата рождения:{" "}
                {m.profile.birth ? dayLabel(m.profile.birth) : "…"}
              </p>
            </>
          )}
        </div>
      )}
      {ai && picks.length === n && (
        <GptConsent
          checked={consent}
          onChange={(consent) => update({ ...draft, consent })}
        />
      )}
      {(spread !== dailyCard || picks.length > 0) && (
        <button
          className="primary full"
          onClick={() => submit(draft)}
          disabled={busy || picks.length !== n || (ai && (!consent || !m.ai))}
        >
          <Sparkles />
          {busy
            ? "Готовим ответ…"
            : ai
              ? "Получить разбор · 1 ответ Медиума"
              : n
                ? "Получить ответ"
                : "Показать результат"}
        </button>
      )}
      <p className="note">
        {ai
          ? m.ai
            ? `Осталось ответов Медиума: ${m.gpt.left}`
            : "Медиум недоступен. Запрос не списан."
          : daily
            ? "Бесплатно · один результат на день"
            : m.plans[m.plan]?.unlimited_readings
              ? "Расклады без ограничений"
              : `1 запрос из ${m.left}`}
      </p>
    </div>
  );
}

export function Interpretation({ r }: { r: Reading }) {
  return (
    <article>
      <p className="kicker">
        {dayLabel(r.day)}
        {!r.guide && ` · ${r.spread}`}
        {r.source === "ai" && " · Медиум"}
      </p>
      {r.question && <h2 className="reading-question">{r.question}</h2>}
      {!!r.cards.length && (
        <div className={`faces ${r.cards.length === 1 ? "single" : ""}`}>
          {r.cards.map((c, i) => (
            <figure key={c.name}>
              {r.cards.length > 1 && <small>{c.position}</small>}
              <div className="flip" style={{ animationDelay: `${i * 110}ms` }}>
                <img src="/back.svg" className="reverse" alt="" />
                <img
                  alt={c.name}
                  style={{ transform: c.reversed ? "rotate(180deg)" : "" }}
                  src={c.id != null ? `/cards/${c.id}.svg` : "/back.svg"}
                />
              </div>
              <figcaption>{c.name}</figcaption>
              {(r.cards.length === 1 || !r.sections || r.source === "ai") && (
                <small>
                  {c.reversed ? "Перевёрнутая · " : ""}
                  {c.theme}
                </small>
              )}
            </figure>
          ))}
        </div>
      )}
      {r.guide ? <GuidedReading r={r} /> : <CardAnswer r={r} />}
      {!r.guide &&
        r.spread !== horoscope &&
        !r.cards.length &&
        !!Object.keys(r.facts || {}).length && (
          <details className="panel">
            <summary>Данные расчёта</summary>
            {Object.entries(r.facts).map(([k, v]) => (
              <div className="fact" key={k}>
                <span>{k}</span>
                {v}
              </div>
            ))}
          </details>
        )}
    </article>
  );
}
