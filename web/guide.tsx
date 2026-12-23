import React, { useState } from "react";
import {
  Check,
  ChevronDown,
  Copy,
  Footprints,
  MessageCircle,
  Moon,
  Orbit,
  Sun,
} from "lucide-react";
import { Account, GuideExample, Reading, copy, haptic } from "./client";

function Pair({ facts, guide }: GuideExample) {
  const voices = guide?.voices;
  return (
    <div className="pair-sky">
      <span>
        <small>Вы</small>
        {facts["Знак"]}
        {voices && <small>«{voices[0]}»</small>}
      </span>
      <svg
        viewBox="0 0 112 68"
        aria-hidden="true"
        fill="none"
        stroke="currentColor"
      >
        <g className="pair-left">
          <circle cx="38" cy="34" r="26" />
          <circle cx="38" cy="34" r="31" strokeDasharray="1 5" opacity=".65" />
          <path
            d="M38 8a26 26 0 0 0 0 52q-34-26 0-52Z"
            fill="currentColor"
            stroke="none"
            opacity=".65"
          />
          <circle cx="19" cy="16" r="3" fill="currentColor" />
        </g>
        <g className="pair-right">
          <circle cx="74" cy="34" r="26" />
          <circle cx="74" cy="34" r="31" strokeDasharray="1 5" opacity=".65" />
          <path
            d="M74 8a26 26 0 0 1 0 52q34-26 0-52Z"
            fill="currentColor"
            stroke="none"
            opacity=".65"
          />
          <circle cx="98" cy="44" r="3" fill="currentColor" />
        </g>
        <path
          d="M56 22q1 11 10 12-9 1-10 12-1-11-10-12 9-1 10-12"
          fill="currentColor"
          stroke="none"
        />
      </svg>
      <span>
        <small>Партнёр</small>
        {facts["Знак партнёра"]}
        {voices && <small>«{voices[1]}»</small>}
      </span>
    </div>
  );
}

function CopyPhrase({ text }: { text: string }) {
  const [label, set] = useState("Копировать фразу");
  return (
    <button
      type="button"
      className="phrase-copy"
      onClick={async () => {
        try {
          await copy(text);
          set("Фраза скопирована");
          haptic();
        } catch {
          set("Выделите фразу вручную");
        }
      }}
    >
      {label === "Фраза скопирована" ? <Check /> : <Copy />}
      <span aria-live="polite">{label}</span>
    </button>
  );
}

export function GuidedReading({
  r,
  preview = false,
}: {
  r: GuideExample;
  preview?: boolean;
}) {
  const match = r.spread === "Совместимость";
  const sky = r.spread === "Гороскоп";
  const [lead, ...parts] = r.sections || [];
  if (!lead || !r.guide) return null;
  return (
    <div
      className={`guided ${match ? "match" : sky ? "horoscope" : "numbers"}`}
    >
      <div className="guide-cover">
        {match ? (
          <Pair {...r} />
        ) : (
          <div className="guide-symbol">
            {sky ? <Sun /> : <Orbit />}
            {r.facts["Знак"] || "Для всех знаков"}
          </div>
        )}
        <h2>{lead.title}</h2>
        <p>{lead.text}</p>
        {parts.map(({ kind, title, text }) =>
          kind === "repair" ? (
            <details key={kind} className="guide-basis guide-repair">
              <summary>
                {title}
                <ChevronDown />
              </summary>
              <p>{text}</p>
            </details>
          ) : (
            <div className={`guide-${kind}`} key={kind}>
              <strong>
                {kind === "step" && <Footprints />}
                {kind === "phrase" && <MessageCircle />}
                {title}
              </strong>
              <p>{text}</p>
              {kind === "phrase" && !preview && <CopyPhrase text={text} />}
            </div>
          ),
        )}
      </div>
      <small className="guide-note">
        {match
          ? "Роли могут быть и обратными. Даты не определяют чувства или будущее пары."
          : "Символическая подсказка для размышления, не предсказание."}
      </small>
      <details className="guide-basis">
        <summary>
          Почему именно эта тема?
          <ChevronDown />
        </summary>
        {r.guide.basis.map(({ title, text }) => (
          <div key={title}>
            <strong>{title}</strong>
            <p>{text}</p>
          </div>
        ))}
        {sky && (
          <details>
            <summary>
              Положение планет и Луны
              <ChevronDown />
            </summary>
            {Object.entries(r.facts).map(([key, value]) => (
              <div className="fact" key={key}>
                <span>{key}</span>
                {value}
              </div>
            ))}
          </details>
        )}
      </details>
      {r.original && (
        <details className="guide-basis">
          <summary>
            Первоначальный текст
            <ChevronDown />
          </summary>
          <p>{r.original}</p>
        </details>
      )}
    </div>
  );
}

const lenses: Record<string, string> = {
  "Три карты":
    "Начните с настоящего. Первая карта — что могло повлиять на ситуацию, третья — один из возможных вариантов развития.",
  "Пять карт":
    "Сначала посмотрите на совет. Затем сравните его с препятствием: что может помешать сделать этот шаг?",
  Отношения:
    "Начните с сильной стороны пары. Подумайте, как она может помочь в сложном разговоре. Чувства другого человека лучше уточнить у него.",
  Неделя:
    "Выберите по одной идее на каждый день. Вечером сравните её с тем, что произошло на самом деле.",
};

const steps: Record<string, string> = {
  love: "Вспомните последний разговор. Что человек сказал прямо, а что вы додумали? Задайте один вопрос об этом без упрёка.",
  ex: "Запишите, чего вам не хватает сейчас: конкретного человека, близости или привычного уклада. От этого зависит, какой шаг поможет именно вам.",
  money:
    "Сверьте одну идею из расклада с цифрами: сколько времени и денег она потребует? Не принимайте финансовых решений только по картам.",
  work: "Вспомните один пример за последнюю неделю, который подтверждает эту версию, и один, который ей противоречит. Что стоит уточнить у коллег?",
  future:
    "Выберите одну вещь, на которую можете повлиять. Что можно подготовить сегодня при любом исходе?",
  self: "Вспомните случай, когда вы уже справлялись с похожей ситуацией. Какой навык можно применить ещё раз?",
  "Окружение и тайны":
    "Карты не раскрывают чужие намерения. Отделите поступок, который вы видели сами, от предположений о его причине.",
  "Кармические отношения и духовность":
    "Вспомните два похожих эпизода. Какой момент повторяется и где вы могли бы в следующий раз поступить иначе?",
};

function nextStep(m: Account, r: Reading) {
  const group = Object.keys(m.questions).find((name) =>
    m.questions[name].includes(r.question),
  );
  const focus = Object.keys(m.focuses).find((key) => m.focuses[key] === group);
  return (
    steps[focus || group || ""] ||
    "Выберите одну мысль, которая подходит к вашему вопросу. Через день проверьте её на конкретном примере и запишите, что заметили."
  );
}

export function CardAnswer({ m, r }: { m: Account; r: Reading }) {
  if (!r.sections?.length)
    return (
      <div className="insight">
        <p>{r.answer}</p>
      </div>
    );
  const daily = r.spread === "Карта дня";
  const generated = r.source === "ai";
  const many = !generated && r.cards.length > 1;
  const focus = Math.max(
    0,
    r.cards.findIndex((card) =>
      ["Настоящее", "Совет", "Сила"].includes(card.position),
    ),
  );
  const entries = many ? r.sections.slice(0, r.cards.length) : r.sections;
  const pairs = many ? r.sections.slice(r.cards.length) : [];
  return (
    <>
      {!generated && !daily && (
        <p className="reading-lens">
          {r.source === "book"
            ? "Это авторская трактовка по вашему вопросу."
            : "Это общие значения карт. Сопоставьте их со своим вопросом."}{" "}
          {lenses[r.spread] ||
            "Сверьте подсказку с тем, что вы знаете наверняка."}
        </p>
      )}
      <div className={many ? "panel position-list" : "insight card-story"}>
        {entries.map(({ title, text }, i) =>
          many ? (
            <details key={i} open={i === focus}>
              <summary>
                <span>
                  <small>{title}</small>
                  <strong>{r.cards[i]?.theme || "Посмотреть значение"}</strong>
                </span>
                <ChevronDown />
              </summary>
              <p>{text}</p>
            </details>
          ) : (
            <div key={i}>
              <h2>
                {title === "Совет на день" && <Moon />}
                {title}
              </h2>
              <p>{text}</p>
            </div>
          ),
        )}
      </div>
      {!!pairs.length && (
        <div className="panel combination">
          <h2>Что меняется в сочетании</h2>
          {pairs.map(({ title, text }) => (
            <div key={title}>
              <strong>{title}</strong>
              <p>{text}</p>
            </div>
          ))}
        </div>
      )}
      {!generated && !daily && (
        <div className="guide-step reading-step">
          <strong>
            <Footprints />
            Что можно сделать сейчас
          </strong>
          <p>{nextStep(m, r)}</p>
        </div>
      )}
    </>
  );
}
