import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Feather } from "lucide-react";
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
  // Preserve drafts while navigating between results.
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
            Найти позже: «История → Заметки». Заметка видна только вам и не
            копируется с результатом.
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
export function WeekView({ m }: { m: Account }) {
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
            <small key={c.id}>
              {c.name} · {c.count}×
            </small>
          ))}
        </>
      )}
    </aside>
  );
}

export function normalize(s: string) {
  return s.toLowerCase().replaceAll("ё", "е").trim();
}
