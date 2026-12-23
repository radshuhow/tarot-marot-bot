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
import { GuideExample, Reading, copy, haptic } from "./client";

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
      {!sky && (
        <small className="guide-note">
          {match
            ? "Роли могут быть и обратными. Даты не определяют чувства или будущее пары."
            : "Символическая подсказка для размышления, не предсказание."}
        </small>
      )}
      {!sky && (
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
        </details>
      )}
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

export function CardAnswer({ r }: { r: Reading }) {
  if (!r.sections?.length)
    return (
      <div className="insight">
        <p>{r.answer}</p>
      </div>
    );
  const daily = r.spread === "Карта дня";
  const generated = r.source === "ai";
  const many = !generated && r.cards.length > 1;
  const entries = many ? r.sections.slice(0, r.cards.length) : r.sections;
  const pairs = many ? r.sections.slice(r.cards.length) : [];
  return (
    <>
      <div className={many ? "panel position-list" : "insight card-story"}>
        {entries.map(({ title, text }, i) =>
          many ? (
            <details key={i} open>
              <summary>
                <span>
                  <small>{r.cards[i]?.name || title}</small>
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
                {daily && i === 0 ? "Карта дня" : title}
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
    </>
  );
}
