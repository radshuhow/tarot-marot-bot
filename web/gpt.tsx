import React, { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Check,
  ChevronRight,
  Copy,
  Footprints,
  History,
  LockKeyhole,
  MessageCircle,
  Orbit,
  Sparkles,
  WandSparkles,
} from "lucide-react";
import type { Run } from "./account";
import { Account, InsightMode, Reading, api, copy, haptic } from "./client";

export const gptTitle = "Медиум";

const starters: Record<string, string> = {
  love: "Как рассказать о своих чувствах и сохранить границы?",
  ex: "Что я могу оставить в прошлом после расставания?",
  money: "Что влияет на моё отношение к деньгам?",
  work: "Чему стоит уделить внимание на новой работе?",
  self: "Какую сильную сторону я недооцениваю?",
  future: "Как подготовиться к переменам, если мне тревожно?",
};

function status(m: Account) {
  if (m.gpt_credit_price)
    return `Дополнительный вопрос — ${m.gpt_credit_price} ★ (~49 ₽). Счёт открывается только по кнопке «Оплатить».`;
  if (m.plan === "FREE" && m.plans.FREE.unlimited_readings)
    return m.gpt.ready
      ? "Медиум ещё готовит предыдущий ответ."
      : "Медиум временно недоступен.";
  if (m.test) return "В демо личные ответы отключены.";
  if (!m.unlimited)
    return "Свои вопросы Медиуму доступны только на тарифе Unlimited.";
  if (!m.gpt.ready)
    return "Медиум сейчас недоступен. Обычные расклады работают.";
  if (!m.gpt.paid) return "Платёж не подтверждён. Не платите повторно.";
  if (m.gpt.busy) return "Предыдущий ответ ещё готовится.";
  if (m.gpt.blocked) return "Лимит попыток исчерпан.";
  if (!m.gpt.limit) return "Ответы Медиума временно отключены.";
  if (!m.gpt.left)
    return "Лимит обновится в полночь по вашему часовому поясу, если тариф ещё действует.";
  return `Осталось ответов Медиума: ${m.gpt.left} из ${m.gpt.limit}`;
}

export function GptLink({ m, open }: { m: Account; open: () => void }) {
  const trial = m.plan === "FREE" && m.plans.FREE.unlimited_readings;
  if (!m.unlimited && !trial) return null;
  return (
    <button className="practice gpt-link" onClick={open}>
      <span className="emblem">
        <WandSparkles />
      </span>
      <span>
        <strong>Свой вопрос</strong>
        <small>
          {trial
            ? m.free_summary
              ? "Три карты · безлимит на время тестов"
              : status(m)
            : m.gpt.paid
              ? `Свой вопрос · осталось ${m.gpt.left}`
              : "Свой вопрос, разбор и первый шаг"}
        </small>
      </span>
      <ChevronRight />
    </button>
  );
}

function Access({
  m,
  plans,
  support,
}: {
  m: Account;
  plans: () => void;
  support: () => void;
}) {
  return (
    <>
      <small>{status(m)}</small>
      {m.unlimited && (!m.gpt.paid || m.gpt.blocked || !m.gpt.ready) && (
        <button className="secondary full" onClick={support}>
          Написать в поддержку
        </button>
      )}
      {!m.unlimited && (
        <button className="secondary full" onClick={plans}>
          <LockKeyhole /> Посмотреть Unlimited
        </button>
      )}
    </>
  );
}

export function GptStart({
  m,
  value,
  write,
  choose,
  plans,
  support,
  history,
  pay,
}: {
  m: Account;
  value: string;
  write: (v: string) => void;
  choose: (q: string) => void;
  plans: () => void;
  support: () => void;
  history: () => void;
  pay: (plan: string) => void;
}) {
  const question = value.trim();
  const first = starters[m.profile.focus || ""] || starters.self;
  return (
    <>
      <div className="panel oracle">
        <div className="oracle-sky" aria-hidden="true">
          {[1, 9, 17].map((id) => (
            <img
              key={id}
              src={m.ai || m.free_summary ? "/back.svg" : `/cards/${id}.jpg`}
              alt=""
            />
          ))}
        </div>
        {m.ai || m.free_summary || m.gpt_credit_price ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (question) choose(question);
            }}
          >
            <small className="gold">{status(m)}</small>
            <h2>О чём хотите спросить?</h2>
            <textarea
              value={value}
              onChange={(e) => write(e.target.value)}
              aria-label="Ваш вопрос Медиуму"
              placeholder="Что мне важно понять в этой ситуации?"
              rows={3}
              maxLength={500}
              required
            />
            <small>
              Не указывайте имена, даты или контакты. {value.length} / 500
            </small>
            <div className="starters">
              {[first, "Что может помочь мне сделать первый шаг?"].map((q) => (
                <button key={q} type="button" onClick={() => write(q)}>
                  <Sparkles />
                  {q}
                </button>
              ))}
            </div>
            {m.book_questions.includes(question) ||
            Object.hasOwn(m.question_aliases, question) ? (
              <p>
                Этот вопрос есть в авторской колоде. Сначала откроется обычный
                расклад, а Медиуму можно будет задать уточняющий вопрос.
              </p>
            ) : null}
            <button type="submit" disabled={!question} className="primary full">
              Выбрать три карты <ArrowRight />
            </button>
            <small className="note">
              Отправка только после выбора карт и подтверждения.
              {m.gpt_credit_price
                ? ` Каждый запрос — ${m.gpt_credit_price} ★.`
                : ""}
            </small>
            {m.gpt_credit_price ? (
              <button
                type="button"
                className="secondary full"
                onClick={() => pay("GPT_CREDIT")}
              >
                Оплатить {m.gpt_credit_price} ★ (~49 ₽) и получить ответ
              </button>
            ) : null}
          </form>
        ) : (
          <>
            <div className="kicker">Пример · без запроса</div>
            <h2>Как вернуться к любимому делу?</h2>
            <p>
              Маг напоминает, что у вас уже есть опыт. Отшельник предлагает
              убрать лишний шум, а Звезда — вспомнить, ради чего вы начинали.
            </p>
            <p className="oracle-action">
              Выделите сегодня 15 минут на любимое занятие. Что захочется
              продолжить завтра?
            </p>
            <Access m={m} plans={plans} support={support} />
          </>
        )}
      </div>
      <button className="row" onClick={history}>
        <History />
        <span>
          <strong>Мои ответы Медиума</strong>
          <small>Открываются без повторного списания</small>
        </span>
        <ChevronRight />
      </button>
    </>
  );
}

const modes = {
  synthesis: {
    title: "Смысл",
    icon: Orbit,
    hint: "Медиум свяжет детали и покажет другой взгляд на ту же ситуацию.",
  },
  steps: {
    title: "Три шага",
    icon: Footprints,
    hint: "Получите один план из трёх небольших действий. Все три шага входят в один ответ.",
  },
  clarify: {
    title: "Уточнить",
    icon: MessageCircle,
    hint: "Добавьте свои обстоятельства или измените пример. Не указывайте имена, даты и контакты.",
  },
};

export function Insights({
  m,
  reading,
  show,
  run,
  notify,
  plans,
  support,
  pay,
}: {
  m: Account;
  reading: Reading;
  show: (r: Reading) => void;
  run: Run;
  notify: (v: string) => void;
  plans: () => void;
  support: () => void;
  pay?: (plan: string) => void;
}) {
  const freeRun = m.plan === "FREE" && !!reading.summary?.length;
  const [mode, select] = useState<InsightMode | undefined>(
    freeRun ? "clarify" : undefined,
  );
  const [question, write] = useState("");
  const [waiting, wait] = useState(false);
  const latest = useRef<HTMLDetailsElement>(null);
  const cache = useQueryClient();
  const answers = reading.insights || [];
  const starter =
    reading.guide?.followup ||
    (reading.spread === "Карта дня"
      ? "У меня сегодня важный разговор. Как применить совет этой карты?"
      : "Что из этого я могу проверить на практике уже на этой неделе?");
  const names = reading.cards.map((c) => c.name);
  const withCard = [
    (c: string) => `Что ${c} советует сделать в первую очередь?`,
    (c: string) => `Какой итог показывает ${c}?`,
    (c: string) => `Что ${c} говорит о ближайших днях?`,
    (c: string) => `Что подсказывает ${c} про первый шаг?`,
    (c: string) => `Что ${c} говорит про мои действия?`,
  ];
  const plain: ((c: string) => string)[] = [
    () => "Что я могу упустить в этой ситуации?",
    () => "Что изменится, если я подожду неделю?",
    () => "Стоит ли мне действовать сейчас или подождать?",
    () => "Что мне стоит пересмотреть в своём подходе?",
    () => "Что я чувствую в этой ситуации правильно?",
    () => "Какой совет карт самый важный прямо сейчас?",
  ];
  const seed = reading.reading_id || 0;
  const pool = names.length
    ? [...withCard, ...plain]
    : plain;
  const order = pool
    .map((_, i) => i)
    .sort((a, b) => ((a * 7 + seed) % 13) - ((b * 7 + seed) % 13));
  const suggestions = order
    .slice(0, 3)
    .map((i, slot) => {
      const c = names.length ? names[(seed + slot) % names.length] : "";
      const q = pool[i](c).replace(/\s{2,}/g, " ").trim();
      return q;
    })
    .filter(
      (q, i, all) =>
        all.indexOf(q) === i &&
        !answers.some((a) => a.followup.toLowerCase() === q.toLowerCase()),
    );
  const canSuggest = suggestions.length > 0;
  const context =
    reading.cards.length > 0
      ? "Добавьте свои обстоятельства. Медиум разберёт их по тем же картам, без нового расклада."
      : "Расскажите, к какому делу хотите применить совет. Медиум предложит шаги по этому же расчёту.";
  const followup =
    mode === "clarify" ? question.trim().replace(/\s+/g, " ") : "";
  const same =
    mode &&
    answers.find(
      (a) =>
        a.mode === mode && a.followup.toLowerCase() === followup.toLowerCase(),
    );
  const available = (Object.keys(modes) as InsightMode[]).filter(
    (k) =>
      (m.unlimited || (freeRun && k === "clarify")) &&
      answers.filter((a) => a.mode === k).length < (k === "clarify" ? 3 : 1),
  );
  const canAsk = m.unlimited || freeRun;
  if (!answers.length && !canAsk) return null;
  function send() {
    if (!mode || same || !(m.ai || freeRun) || waiting) return;
    run(async () => {
      wait(true);
      try {
        const next = await api<Reading>(`gpt/${reading.reading_id}`, "POST", {
          mode,
          followup,
          consent: true,
        });
        show(next);
        select(freeRun ? "clarify" : undefined);
        write("");
        haptic();
        await Promise.all(
          ["saved", "notes", "gpt"].map((key) =>
            cache.invalidateQueries({ queryKey: [key] }),
          ),
        );
        requestAnimationFrame(() =>
          latest.current?.scrollIntoView({ block: "center" }),
        );
      } finally {
        wait(false);
      }
    });
  }
  return (
    <div className="panel oracle-extra">
      <h2>
        <WandSparkles />
        {answers.length ? "Сохранено · Медиум" : "Разбор с Медиумом"}
      </h2>
      {!answers.length && <p>{context}</p>}
      {answers.map((a, i) => (
        <details
          className="oracle-answer"
          key={i}
          open={i === answers.length - 1}
          ref={i === answers.length - 1 ? latest : undefined}
        >
          <summary>
            {a.followup ||
              (a.mode === "steps" ? "План действий" : "Общий смысл")}
          </summary>
          {a.sections.map((s) => (
            <div key={s.title}>
              <strong>{s.title}</strong>
              <p>{s.text}</p>
            </div>
          ))}
          <button
            className="secondary"
            onClick={() =>
              run(async () => {
                await copy(
                  a.sections.map((s) => `${s.title}\n${s.text}`).join("\n\n"),
                );
                notify("Разбор скопирован");
              }, false)
            }
          >
            <Copy />
            Копировать разбор
          </button>
        </details>
      ))}
      {canAsk &&
        !!available.length &&
        (m.ai || freeRun ? (
          <>
            <small className="gold">
              {freeRun
                ? m.free_summary
                  ? "Уточняющий вопрос по этому раскладу."
                  : m.gpt_credit_price
                    ? `Уточняющий вопрос — ${m.gpt_credit_price} ★ (~49 ₽) за вопрос.`
                    : status(m)
                : `${status(m)}. Каждый вариант ниже — один отдельный ответ.`}
            </small>
            {!freeRun && (
              <div className="oracle-modes">
                {available.map((k) => {
                  const Icon = modes[k].icon;
                  return (
                    <button
                      key={k}
                      aria-pressed={k === mode}
                      onClick={() => {
                        select(k === mode ? undefined : k);
                                      }}
                    >
                      <Icon />
                      {modes[k].title}
                    </button>
                  );
                })}
              </div>
            )}
            {mode && (
              <div className="oracle-options">
                <p>{modes[mode].hint}</p>
                {mode === "clarify" && (
                  <>
                    {canSuggest &&
                      !question &&
                      suggestions.map((q) => (
                        <button
                          key={q}
                          className="starter-question"
                          onClick={() => write(q)}
                        >
                          <small>Пример вопроса</small>
                          {q}
                        </button>
                      ))}
                    <textarea
                      rows={3}
                      maxLength={240}
                      value={question}
                      onChange={(e) => {
                        write(e.target.value);
                                      }}
                      aria-label="Уточняющий вопрос"
                      placeholder="Что я могу не замечать?"
                    />
                    <small>
                      Осталось уточнений к этому результату:{" "}
                      {3 - answers.filter((a) => a.mode === "clarify").length}{" "}
                      из 3.
                    </small>
                  </>
                )}
                {freeRun && !m.free_summary && m.gpt_credit_price && pay && (
                  <button
                    type="button"
                    className="secondary full"
                    onClick={() => pay("GPT_CREDIT")}
                  >
                    Оплатить {m.gpt_credit_price} ★ (~49 ₽) и задать вопрос
                  </button>
                )}
                {same ? (
                  <small>
                    <Check size={14} /> Ответ уже сохранён в этом раскладе.
                  </small>
                ) : (
                  <>
                    <button
                      className="primary full"
                      onClick={send}
                      disabled={
                        waiting || (mode === "clarify" && !followup)
                      }
                    >
                      <Sparkles />
                      {waiting
                        ? "Готовим разбор…"
                        : "Отправить · 1 ответ Медиума"}
                    </button>
                  </>
                )}
              </div>
            )}
          </>
        ) : (
          <>
            {!answers.length && (
              <details className="oracle-answer">
                <summary>Пример уточнения · 1 ответ Медиума</summary>
                <p>{starter}</p>
                <small>
                  Вместо уточнения можно выбрать общий смысл или план из трёх
                  шагов. Каждый вариант — один ответ Медиума.
                </small>
              </details>
            )}
            <Access m={m} plans={plans} support={support} />
          </>
        ))}
    </div>
  );
}

export interface GptStats {
  model: string;
  configured: boolean;
  paused: boolean;
  ready: boolean;
  budget: Record<"day" | "month" | "total", { used: number; limit: number }>;
  attempts: number;
  completed: number;
  uncertain: number;
  input_tokens: number;
  output_tokens: number;
  last_error: string;
}

export function Meter({
  data,
  change,
}: {
  data: GptStats;
  change: (paused: boolean) => void;
}) {
  const periods = { day: "День", month: "Месяц", total: "За всё время" };
  const usd = (n: number) =>
    "$" +
    n.toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 6,
    });
  return (
    <div className="panel gpt-meter">
      <h2>
        <Orbit />
        Бюджет Медиума
      </h2>
      <small>
        {data.model} ·{" "}
        {data.paused
          ? "Остановлен"
          : !data.configured
            ? "Отключён"
            : data.ready
              ? "Доступен"
              : "Пауза или лимит"}
      </small>
      {(Object.keys(periods) as (keyof typeof periods)[]).map((k) => {
        const { used, limit } = data.budget[k];
        return (
          <div key={k}>
            <div className="fact">
              <span>{periods[k]}</span>
              {usd(used)} / {usd(limit)}
            </div>
            <progress aria-label={periods[k]} max={limit || 1} value={used} />
          </div>
        );
      })}
      <small>Оценка с резервами, границы по UTC. Это не баланс провайдера.</small>
      <div className="fact">
        <span>Ответы / попытки</span>
        {data.completed} / {data.attempts}
      </div>
      <div className="fact">
        <span>Токены · вход / выход</span>
        {data.input_tokens} / {data.output_tokens}
      </div>
      <div className="fact">
        <span>Без подтверждения расхода</span>
        {data.uncertain}
      </div>
      {data.last_error && <small>Последняя ошибка: {data.last_error}</small>}
      <button className="secondary full" onClick={() => change(!data.paused)}>
        {data.paused
          ? "Возобновить работу Медиума"
          : "Остановить запросы Медиуму"}
      </button>
    </div>
  );
}
