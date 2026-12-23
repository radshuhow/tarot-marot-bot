import React, { useRef, useState } from "react";
import {
  ArrowRight,
  Check,
  ChevronLeft,
  ChevronRight,
  Gift,
  Heart,
  Layers3,
  LockKeyhole,
  Moon,
  Orbit,
  Search,
  Shuffle,
  Sparkles,
  Sun,
  WandSparkles,
  X,
} from "lucide-react";
import { Account, Reading, dayLabel, haptic, requestKey } from "./client";
import { LibraryLink } from "./diary";

export const dailyCard = "Карта дня";
export const horoscope = "Гороскоп";
export const questions = "Задать вопрос";
const practices = [
  [questions, "Выберите тему и расклад", Layers3],
  [horoscope, "Что говорят звёзды сегодня", Sun],
  ["Нумерология", "Число пути и энергия дня", Orbit],
  ["Совместимость", "Два знака и две даты", Heart],
] as const;

export function locked(m: Account, spread: string) {
  return (
    ["FREE", "BASIC"].includes(m.plan) && !m.basic_spreads.includes(spread)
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
  bonus,
  pick,
  library,
}: {
  m: Account;
  start: (s: string) => void;
  bonus: () => void;
  pick: (q: string) => void;
  library: () => void;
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
          <div className="fan" aria-hidden="true">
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
          </div>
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
          <h2>Мои практики</h2>
          <div className="practice-list">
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
                    <strong>{title}</strong>
                    <small>
                      {m.daily[title] ? "Открыть прогноз" : subtitle}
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
          </div>
          <button className="bonus" disabled={m.bonus_claimed} onClick={bonus}>
            <Gift />
            <span>
              <strong>{m.bonus_claimed ? "Бонус получен" : "Бонус дня"}</strong>
              <small>
                {m.bonus_claimed
                  ? "Следующий — завтра"
                  : "+1 запрос на любой доступный расклад"}
              </small>
            </span>
            {m.bonus_claimed ? <Check /> : <b>Забрать</b>}
          </button>
          <LibraryLink open={library} />
        </div>
      </div>
    </>
  );
}

export function Questions({
  m,
  pick,
  plans,
  filter,
  search,
  group,
  expand,
}: {
  m: Account;
  pick: (q: string) => void;
  plans: () => void;
  filter: string;
  search: (v: string) => void;
  group: string;
  expand: (v: string) => void;
}) {
  const [custom, edit] = useState("");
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
      {m.ai &&
        (m.plan === "VIP" ? (
          <form
            className="panel"
            onSubmit={(e) => {
              e.preventDefault();
              pick(custom.trim());
            }}
          >
            <label>
              Свой вопрос
              <textarea
                maxLength={500}
                rows={3}
                value={custom}
                onChange={(e) => edit(e.target.value)}
                placeholder="Что вас волнует?"
              />
            </label>
            <button disabled={!custom.trim()} className="primary">
              Выбрать расклад <ArrowRight />
            </button>
          </form>
        ) : (
          <button className="row" onClick={plans}>
            <WandSparkles />
            Свой вопрос <span className="tag">VIP</span>
          </button>
        ))}
    </>
  );
}

export function Spreads({
  m,
  question,
  choose,
}: {
  m: Account;
  question: string;
  choose: (s: string) => void;
}) {
  return (
    <>
      <p className="quote">{question}</p>
      <p className="muted">
        {m.book_questions.includes(question)
          ? "Авторская трактовка для каждой карты"
          : m.ai
            ? "Индивидуальная трактовка AI"
            : "Общие значения карт и советы для размышления"}{" "}
        · 1 запрос
      </p>
      {Object.entries(m.spreads)
        .filter(([name, slots]) => name !== dailyCard && slots.length)
        .map(([s, slots]) => (
          <button className="row" key={s} onClick={() => choose(s)}>
            <span className="number">{slots.length}</span>
            <span>
              <strong>{s}</strong>
              <small>{slots.join(" · ")}</small>
            </span>
            {locked(m, s) ? (
              <span className="tag">
                <LockKeyhole size={12} /> Premium
              </span>
            ) : (
              <ChevronRight />
            )}
          </button>
        ))}
    </>
  );
}

export interface Draft {
  question: string;
  spread: string;
  key: string;
  picks: number[];
  partner: string;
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
  submit: () => void;
  busy: boolean;
}) {
  const { spread, question, picks, partner, consent } = draft;
  const positions = m.spreads[spread];
  const n = positions.length;
  const daily = spread === dailyCard || spread === horoscope;
  const needsPartner = spread === "Совместимость";
  const ai =
    m.ai && spread !== dailyCard && !m.book_questions.includes(question);
  const [round, shuffle] = useState(0);
  const deck = useRef<HTMLDivElement>(null);
  function change(changes: Partial<Draft>) {
    update({ ...draft, ...changes, key: requestKey() });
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
          {n > 1 && (
            <div className="slots">
              {positions.map((p, i) => (
                <button
                  key={p}
                  disabled={i >= picks.length}
                  onClick={() => pick(picks[i])}
                >
                  {i + 1}. {p}
                  {i < picks.length && <X size={14} />}
                </button>
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="panel">
          {spread === horoscope ? (
            <>
              <Sun className="astro" />
              <h2>{dayLabel(m.today, true)}</h2>
              <p>
                Положение Солнца, Луны и планет на 12:00 UTC.
                {!m.profile.birth &&
                  " Для прогноза по знаку можно указать дату рождения в профиле."}
              </p>
            </>
          ) : (
            <>
              <Orbit className="astro" />
              <p>
                Ваша дата рождения:{" "}
                {m.profile.birth ? dayLabel(m.profile.birth) : "…"}
              </p>
              {needsPartner && (
                <label>
                  Дата рождения партнёра
                  <input
                    type="date"
                    min="1900-01-01"
                    max={m.today}
                    required
                    value={partner}
                    onChange={(e) => change({ partner: e.target.value })}
                  />
                </label>
              )}
            </>
          )}
        </div>
      )}
      {ai && (
        <label className="toggle">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => change({ consent: e.target.checked })}
          />
          <span>
            Разрешаю отправить вопрос, карты, язык и результаты расчётов
            AI-провайдеру. Имя и даты рождения не передаются.
          </span>
        </label>
      )}
      <button
        className="primary full"
        onClick={submit}
        disabled={
          busy ||
          picks.length !== n ||
          (needsPartner &&
            (!partner || partner > m.today || partner < "1900-01-01")) ||
          (ai && !consent)
        }
      >
        <Sparkles />
        {busy ? "Готовим ответ…" : n ? "Получить ответ" : "Показать результат"}
      </button>
      <p className="note">
        {daily
          ? "Бесплатно · один результат на день"
          : `Стоимость — 1 запрос · доступно ${m.left}`}
      </p>
    </div>
  );
}

export function Interpretation({
  r,
  learn,
}: {
  r: Reading;
  learn: (id: number) => void;
}) {
  return (
    <article>
      <p className="kicker">
        {dayLabel(r.day)} · {r.spread}
      </p>
      {r.question && <h2 className="reading-question">{r.question}</h2>}
      {!!r.cards.length && (
        <div className={`faces ${r.cards.length === 1 ? "single" : ""}`}>
          {r.cards.map((c, i) => (
            <figure key={c.name}>
              {r.cards.length > 1 && <small>{c.position}</small>}
              <button
                className="flip"
                aria-label={`Значение: ${c.name}`}
                disabled={c.id == null}
                onClick={() => c.id != null && learn(c.id)}
                style={{ animationDelay: `${i * 110}ms` }}
              >
                <img src="/back.svg" className="reverse" alt="" />
                <img
                  alt={c.name}
                  style={{ transform: c.reversed ? "rotate(180deg)" : "" }}
                  src={c.id != null ? `/cards/${c.id}.svg` : "/back.svg"}
                />
              </button>
              <figcaption>{c.name}</figcaption>
              {(r.cards.length === 1 || !r.sections) && (
                <small>
                  {c.reversed ? "Перевёрнутая · " : ""}
                  {c.theme}
                </small>
              )}
            </figure>
          ))}
        </div>
      )}
      {!!r.cards.length && (
        <p className="note">
          Нажмите на карту, чтобы изучить её значение бесплатно
        </p>
      )}
      {r.source === "local" && r.cards.length > 0 && (
        <p className="note">
          Общие значения карт для самостоятельного прочтения
        </p>
      )}
      <div className="insight">
        {r.sections ? (
          r.sections.map(({ title, text }, i) => (
            <div key={i}>
              <h2>
                {title === "Совет на день" && <Moon />}
                {title}
              </h2>
              {r.cards.length > 1 && r.cards[i] && (
                <small className="gold">{r.cards[i].theme}</small>
              )}
              <p>{text}</p>
            </div>
          ))
        ) : (
          <p>{r.answer}</p>
        )}
      </div>
      {!!Object.keys(r.facts || {}).length && (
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
