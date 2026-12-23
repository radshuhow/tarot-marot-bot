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
  Orbit,
  Search,
  Shuffle,
  Sparkles,
  Sun,
  X,
} from "lucide-react";
import { Account, Reading, dayLabel, haptic, requestKey } from "./client";
import { LibraryLink } from "./diary";
import { GptConsent, GptLink, gptTitle } from "./gpt";
import { CardAnswer, GuidedReading } from "./guide";

export const dailyCard = "Карта дня";
export const horoscope = "Гороскоп";
export const questions = "Задать вопрос";
const practices = [
  [questions, "Выберите тему и расклад", Layers3],
  [horoscope, "Тема дня и короткий совет", Sun],
  ["Нумерология", "Как применить число дня на практике", Orbit],
  ["Совместимость", "Что обсудить и как начать разговор", Heart],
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
  bonus,
  pick,
  library,
  revisit,
}: {
  m: Account;
  start: (s: string) => void;
  bonus: () => void;
  pick: (q: string) => void;
  library: () => void;
  revisit: (reading: Reading) => void;
}) {
  const opened = m.daily[dailyCard]?.cards[0];
  const recommended = suggestion(m);
  const lastPair = m.history.find(
    (r) =>
      r.spread === "Совместимость" &&
      r.guide &&
      r.day <= m.today &&
      Date.parse(m.today) - Date.parse(r.day) <= 7 * 86400000,
  );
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
                      {title === questions ? "Готовые вопросы" : title}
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
          </div>
          {lastPair && (
            <button className="row revisit" onClick={() => revisit(lastPair)}>
              <Heart />
              <span>
                <strong>
                  {lastPair.day === m.today
                    ? "Перечитать разбор пары"
                    : "Как прошёл разговор?"}
                </strong>
                <small>{lastPair.sections?.[0]?.title} · бесплатно</small>
              </span>
              <ChevronRight />
            </button>
          )}
          <button className="bonus" disabled={m.bonus_claimed} onClick={bonus}>
            <Gift />
            <span>
              <strong>{m.bonus_claimed ? "Бонус получен" : "Бонус дня"}</strong>
              <small>
                {m.bonus_claimed
                  ? "Следующий — завтра"
                  : "+1 обычный запрос · без GPT"}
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

export function Spreads({
  m,
  question,
  gpt,
  change,
  choose,
}: {
  m: Account;
  question: string;
  gpt: boolean;
  change: (gpt: boolean) => void;
  choose: (s: string) => void;
}) {
  const book = m.book_questions.includes(question);
  const listed = Object.values(m.questions).some((qs) => qs.includes(question));
  return (
    <>
      <p className="quote">{question}</p>
      {listed && !book && m.ai && (
        <div className="tabs">
          <button aria-pressed={!gpt} onClick={() => change(false)}>
            Обычный
          </button>
          <button aria-pressed={gpt} onClick={() => change(true)}>
            С GPT
          </button>
        </div>
      )}
      <p className="muted">
        {book
          ? "Авторский ответ по вашему вопросу. Любой размер расклада стоит 1 обычный запрос."
          : gpt
            ? `Личный разбор · 1 GPT из ${m.gpt.left}. Обычный запрос не расходуется.`
            : "Общие значения карт и советы · 1 обычный запрос за весь расклад"}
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
  submit: () => void;
  busy: boolean;
}) {
  const { spread, question, picks, partner, consent } = draft;
  const positions = m.spreads[spread];
  const n = positions.length;
  const daily = spread === dailyCard || spread === horoscope;
  const needsPartner = spread === "Совместимость";
  const ai = draft.gpt;
  const [round, shuffle] = useState(0);
  const deck = useRef<HTMLDivElement>(null);
  function change(changes: Pick<Draft, "picks"> | Pick<Draft, "partner">) {
    update({ ...draft, ...changes, consent: false, key: requestKey() });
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
                Тема дня по Луне, пример из жизни и одно действие, которое можно
                попробовать.
                {!m.profile.birth &&
                  " Для совета по вашему знаку добавьте дату рождения в профиль."}
              </p>
            </>
          ) : (
            <>
              {needsPartner ? (
                <Heart className="astro" />
              ) : (
                <Orbit className="astro" />
              )}
              <h2>
                {needsPartner
                  ? "О чём поговорить вдвоём?"
                  : "Что попробовать сегодня?"}
              </h2>
              <p>
                {needsPartner
                  ? "По двум датам подберём пример из жизни пары, фразу для разговора и задание на двоих. Если уже вводили эти даты, перечитайте результат в истории бесплатно."
                  : "Свяжем число пути с числом дня. Вы получите пример, небольшой шаг и вопрос для дневника. Значения чисел можно открыть отдельно."}
              </p>
              <p>
                Ваша дата рождения:{" "}
                {m.profile.birth ? dayLabel(m.profile.birth) : "…"}
              </p>
              {needsPartner && (
                <>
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
                  <small>
                    Используйте дату с согласия партнёра. В истории останутся
                    только его знак и число, без самой даты.
                  </small>
                </>
              )}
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
      <button
        className="primary full"
        onClick={submit}
        disabled={
          busy ||
          picks.length !== n ||
          (needsPartner &&
            (!partner || partner > m.today || partner < "1900-01-01")) ||
          (ai && (!consent || !m.ai))
        }
      >
        <Sparkles />
        {busy
          ? "Готовим ответ…"
          : ai
            ? "Получить разбор · 1 GPT"
            : n
              ? "Получить ответ"
              : "Показать результат"}
      </button>
      <p className="note">
        {ai
          ? m.ai
            ? `Осталось запросов GPT: ${m.gpt.left}`
            : "Сейчас GPT недоступен. Запрос не списан."
          : daily
            ? "Бесплатно · один результат на день"
            : `1 обычный запрос из ${m.left} · GPT не расходуется`}
      </p>
    </div>
  );
}

export function Interpretation({
  m,
  r,
  learn,
}: {
  m: Account;
  r: Reading;
  learn: (id: number) => void;
}) {
  return (
    <article>
      <p className="kicker">
        {dayLabel(r.day)}
        {!r.guide && ` · ${r.spread}`}
        {r.source === "ai" && " · GPT"}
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
      {!!r.cards.length && (
        <p className="note">
          Нажмите на карту, чтобы изучить её значение бесплатно
        </p>
      )}
      {r.guide ? <GuidedReading r={r} /> : <CardAnswer m={m} r={r} />}
      {!r.guide && !r.cards.length && !!Object.keys(r.facts || {}).length && (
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
