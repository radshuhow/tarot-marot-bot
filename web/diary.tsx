import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, ChevronRight, Feather, Search, X } from "lucide-react";
import { Account, Reading, api, dayLabel } from "./client";
import type { Run } from "./account";

const prompts: Record<string, string> = {
  love: "О чём я хочу спросить прямо, вместо того чтобы додумывать за другого?",
  ex: "Что из прошлого я хочу оставить себе, а с чем могу расстаться?",
  work: "Какой один шаг в работе я могу проверить на практике?",
  money: "Что в моих планах опирается на факты, а что ещё предстоит проверить?",
  self: "Что во мне изменилось за последнее время и чему я хочу уделить внимание?",
  future: "Что зависит от меня прямо сейчас, даже если будущее неясно?",
};
function reflect(m: Account, r: Reading) {
  if (r.guide) return r.guide.journal;
  const topic = Object.keys(m.focuses).find((k) =>
    m.questions[m.focuses[k]]?.includes(r.question),
  );
  if (r.spread === "Совместимость")
    return "Что нам стоит обсудить, чтобы лучше понимать друг друга?";
  if (r.spread === "Карта дня" && r.day !== m.today) {
    const verb =
      m.profile.gender === "Женский"
        ? "заметила"
        : m.profile.gender === "Мужской"
          ? "заметил"
          : null;
    return verb
      ? `Что я ${verb} в тот день? Чем реальность отличалась от моих ожиданий?`
      : "Что в тот день произошло на самом деле? Что оказалось неожиданным?";
  }
  return (
    prompts[topic || m.profile.focus || ""] ||
    "Что здесь откликнулось и какой шаг я хочу попробовать?"
  );
}

type Note = { text: string; version: number };
export function Reflection({
  m,
  r,
  run,
  notify,
}: {
  m: Account;
  r: Reading;
  run: Run;
  notify: (s: string) => void;
}) {
  const client = useQueryClient();
  const key = ["note", r.reading_id];
  const path = `notes/${r.reading_id}`;
  const { data, error, refetch } = useQuery({
    queryKey: key,
    queryFn: () => api<Note>(path),
    retry: false,
  });
  // Keep unsaved edits in memory when the reader opens a card and comes back.
  const draftKey = ["note-draft", r.reading_id];
  const [draft, setDraft] = useState<Note | undefined>(() =>
    client.getQueryData(draftKey),
  );
  function edit(value?: Note) {
    setDraft(value);
    if (value) client.setQueryData(draftKey, value);
    else client.removeQueries({ queryKey: draftKey, exact: true });
  }
  const [confirm, ask] = useState(false);
  const note = draft || data;
  function save(text: string) {
    if (!note) return;
    run(async () => {
      const result = await api<Note>(path, "PUT", {
        text,
        version: note.version,
      });
      client.setQueryData(key, result);
      await client.invalidateQueries({ queryKey: ["notes"] });
      edit(undefined);
      ask(false);
      notify(result.text ? "Заметка сохранена" : "Заметка удалена");
    }, false);
  }
  return (
    <div className="panel reflection" id="reflection">
      <h2>
        <Feather /> Моя заметка
      </h2>
      <p>{reflect(m, r)}</p>
      {error && !note ? (
        <button onClick={() => refetch()}>Загрузить заметку ещё раз</button>
      ) : !note ? (
        <div className="skeleton" />
      ) : (
        <>
          <textarea
            aria-label="Текст заметки"
            maxLength={2000}
            rows={3}
            value={note.text}
            onChange={(e) => {
              ask(false);
              edit({ ...note, text: e.target.value });
            }}
            placeholder="Запишите мысль, решение или то, что случилось потом…"
          />
          <small>
            Найти позже: «История → Заметки». Читать можно бесплатно. Текст не
            отправляется в GPT и не копируется с результатом.
          </small>
          {draft && draft.text !== data?.text && (
            <div className="draft-state">
              <small>
                {data && data.version !== draft.version
                  ? "Заметка изменена на другом устройстве. Скопируйте свой текст перед сбросом."
                  : "Черновик не сохранён"}
              </small>
              <button onClick={() => edit()}>Сбросить</button>
            </div>
          )}
          {confirm ? (
            <div className="actions">
              <button className="secondary" onClick={() => ask(false)}>
                Отмена
              </button>
              <button className="secondary" onClick={() => save("")}>
                Точно удалить
              </button>
            </div>
          ) : (
            <div className="actions">
              <button
                className="secondary"
                disabled={
                  !note.text.trim() ||
                  note.text.trim() === data?.text ||
                  data?.version !== note.version
                }
                onClick={() => save(note.text)}
              >
                Сохранить заметку
              </button>
              {data?.text && <button onClick={() => ask(true)}>Удалить</button>}
            </div>
          )}
        </>
      )}
    </div>
  );
}

type Week = {
  days: Record<string, number>;
  unique: number;
  recurring: { name: string; id: number; count: number }[];
};
export function WeekView({
  m,
  learn,
}: {
  m: Account;
  learn: (id: number) => void;
}) {
  const { data } = useQuery({
    queryKey: ["activity", m.today, m.history[0]?.reading_id],
    queryFn: () => api<Week>("activity"),
  });
  if (!data) return null;
  const days = Object.entries(data.days);
  const total = days.reduce((n, [, count]) => n + count, 0);
  if (!total) return null;
  return (
    <aside className="panel week">
      <strong>Последние 7 дней</strong>
      <small>
        Результатов: {total} · Уникальных карт: {data.unique}
      </small>
      <div className="week-days">
        {days.map(([day, count]) => (
          <div key={day} aria-label={`${dayLabel(day)}: ${count}`}>
            <small>
              {new Date(day + "T12:00").toLocaleDateString("ru", {
                weekday: "short",
              })}
            </small>
            <b className={count ? "active" : ""}>{Number(day.slice(-2))}</b>
          </div>
        ))}
      </div>
      {data.recurring.length > 0 && (
        <>
          <small>Что встречалось чаще одного раза</small>
          {data.recurring.map((c) => (
            <button key={c.id} onClick={() => learn(c.id)}>
              {c.name} · {c.count}× <ChevronRight />
            </button>
          ))}
        </>
      )}
    </aside>
  );
}

export function normalize(s: string) {
  return s.toLowerCase().replaceAll("ё", "е").trim();
}

type Entry = {
  id: number;
  name: string;
  theme: string;
  meaning: string;
  advice: string;
};
const suits = ["Старшие", "Жезлы", "Кубки", "Мечи", "Пентакли"];
const group = (id: number) => (id < 22 ? 0 : 1 + Math.floor((id - 22) / 14));

export function Library({
  selected,
  learn,
}: {
  selected?: number;
  learn: (id: number) => void;
}) {
  const { data, error, refetch } = useQuery({
    queryKey: ["library"],
    queryFn: () => api<Entry[]>("library"),
    staleTime: Infinity,
  });
  const [query, search] = useState("");
  const [suit, filter] = useState(-1);
  const entry = data?.find((c) => c.id === selected);
  if (error)
    return (
      <button className="secondary" onClick={() => refetch()}>
        Не удалось загрузить. Повторить
      </button>
    );
  if (!data) return <div className="skeleton" />;
  if (entry)
    return (
      <article className="study">
        <img alt={entry.name} src={`/cards/${entry.id}.svg`} />
        <small>
          {suits[group(entry.id)]}
          {entry.id < 22 ? " арканы" : ""}
        </small>
        <h2>{entry.name}</h2>
        <p className="gold">{entry.theme}</p>
        <div className="insight">
          <div>
            <h2>Карта в повседневной жизни</h2>
            <p>{entry.meaning}</p>
          </div>
          <div>
            <h2>Совет</h2>
            <p>{entry.advice}</p>
          </div>
        </div>
        <small>Это справочное значение карты, а не новый расклад.</small>
      </article>
    );
  const list = data.filter(
    (c) =>
      (suit === -1 || group(c.id) === suit) &&
      normalize(c.name + " " + c.theme).includes(normalize(query)),
  );
  return (
    <>
      <p className="muted">78 карт · значения и советы без списания запросов</p>
      <label className="search">
        <Search />
        <input
          type="search"
          placeholder="Карта или ключевое слово"
          aria-label="Поиск карты"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        {query && (
          <button aria-label="Очистить" onClick={() => search("")}>
            <X />
          </button>
        )}
      </label>
      <div className="suits">
        {["Все", ...suits].map((s, i) => (
          <button
            key={s}
            aria-pressed={suit === i - 1}
            onClick={() => filter(i - 1)}
          >
            {s}
          </button>
        ))}
      </div>
      {!list.length && (
        <p className="empty">Карт не найдено. Измените масть или запрос.</p>
      )}
      <div className="library-grid">
        {list.map((c) => (
          <button key={c.id} onClick={() => learn(c.id)}>
            <img loading="lazy" alt="" src={`/cards/${c.id}.svg`} />
            {c.name}
          </button>
        ))}
      </div>
    </>
  );
}

export function LibraryLink({ open }: { open: () => void }) {
  return (
    <button className="row library-link" onClick={open}>
      <BookOpen />
      <span>
        <strong>Библиотека карт</strong>
        <small>Все 78 значений · бесплатно</small>
      </span>
      <ChevronRight />
    </button>
  );
}
