import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ChevronDown, Layers3, MessageCircle } from "lucide-react";
import { Account, GuideExample, api } from "./client";
import { GuidedReading } from "./guide";

export interface PlanGoal {
  spread?: string;
  question?: string;
  gpt?: boolean;
  more?: boolean;
}

const order = ["FREE", "BASIC", "PREMIUM", "VIP", "UNLIMITED"];
const benefits: Record<string, string> = {
  FREE: "Познакомиться с картами",
  BASIC: "Расклад на каждый день",
  PREMIUM: "Несколько вопросов и нумерология",
  VIP: "Больше раскладов и нумерология",
  UNLIMITED: "Задать Медиуму свой вопрос",
};

function NumerologyExample() {
  const [open, setOpen] = useState(false);
  const example = useQuery({
    queryKey: ["example", "Нумерология"],
    queryFn: () => api<GuideExample>("example/Нумерология"),
    enabled: open,
    staleTime: Infinity,
    retry: false,
  });
  return (
    <details
      className="plan-terms"
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary>Пример без списания</summary>
      {example.data ? (
        <GuidedReading r={example.data} preview />
      ) : example.error ? (
        <button onClick={() => example.refetch()}>Попробовать снова</button>
      ) : (
        <div className="skeleton" />
      )}
    </details>
  );
}

function count(n: number) {
  const last = n % 10;
  const suffix =
    n % 100 >= 11 && n % 100 <= 14
      ? "ов"
      : last === 1
        ? ""
        : last >= 2 && last <= 4
          ? "а"
          : "ов";
  return `${n} запрос${suffix}`;
}

export function Plans({
  m,
  invoice,
  goal,
  resume,
  support,
}: {
  m: Account;
  invoice: (code: string) => void;
  goal: PlanGoal;
  resume: () => void;
  support: () => void;
}) {
  const numbers = goal.spread === "Нумерология";
  const freeTest = m.plan === "FREE" && m.plans.FREE.unlimited_readings;
  const canContinue =
    goal.spread &&
    (goal.gpt
      ? m.ai
      : (m.plans[m.plan]?.unlimited_readings || m.left > 0) &&
        (!numbers || ["PREMIUM", "VIP", "UNLIMITED"].includes(m.plan)));
  const suggested = goal.gpt
    ? "UNLIMITED"
    : numbers && !goal.more
      ? "PREMIUM"
      : goal.more
        ? order[order.indexOf(m.plan) + 1]
        : undefined;
  const [chosen, choose] = useState(suggested || "");
  return (
    <div className="plans">
      <div className="plan-intro">
        <h2>
          <Layers3 /> Ваш тариф · {m.plan}
        </h2>
        <p>
          {freeTest
            ? "На время тестирования расклады по темам бесплатны и не ограничены по количеству."
            : m.unlimited
              ? "Обычные расклады без ограничений."
              : `Осталось: ${count(m.left)}. Один запрос — расклад из трёх карт${["PREMIUM", "VIP"].includes(m.plan) ? " или нумерология" : ""}.`}
        </p>
        {m.gpt.paid && (
          <p>
            Ответов Медиума сегодня: {m.gpt.left} из {m.gpt.limit}.
          </p>
        )}
        {m.expires && (
          <p>
            Действует до{" "}
            {new Date(m.expires).toLocaleString("ru", {
              day: "numeric",
              month: "long",
              hour: "2-digit",
              minute: "2-digit",
              timeZone: m.profile.zone,
            })}{" "}
            по вашему времени.
          </p>
        )}
        {!freeTest && (
          <small>
            {m.plan === "FREE"
              ? "Лимит обновляется первого числа месяца"
              : "Дневной лимит обновляется в полночь"}{" "}
            по вашему часовому поясу.
          </small>
        )}
        {numbers && (
          <>
            <p>Нумерология доступна с Premium.</p>
            <NumerologyExample />
          </>
        )}
        {canContinue && (
          <button className="primary full" onClick={resume}>
            Продолжить расклад <ArrowRight />
          </button>
        )}
      </div>
      <h2 className="offers-title">Выберите тариф</h2>
      <p className="plan-message">
        {m.demo_plans
          ? "Демо · можно менять тариф без оплаты. Личные ответы отключены."
          : "Оплата только в Telegram Stars. Цены в рублях — ориентир, стоимость звёзд зависит от способа покупки."}
      </p>
      {order.map((code) => {
        const plan = m.plans[code];
        if (!plan) return null;
        const free = code === "FREE";
        const unlimited = code === "UNLIMITED";
        const current = m.plan === code;
        const price = m.stars[code];
        const expanded = chosen === code;
        return (
          <div
            key={code}
            className={`offer${expanded ? " selected" : ""}`}
            data-plan={code}
          >
            <button
              className="offer-label"
              aria-expanded={expanded}
              aria-controls={`plan-${code}`}
              onClick={() => choose(expanded ? "" : code)}
            >
              <span className="offer-name">
                <b>{code}</b>
                {current && <span className="tag">Ваш</span>}
              </span>
              <span className="offer-price">
                {free ? "Бесплатно" : price ? `${price} ★` : `${plan.rub} ₽`}
                {!free && (
                  <small>{price ? `≈ ${plan.rub} ₽ · ` : ""}30&nbsp;дней</small>
                )}
              </span>
              <ChevronDown />
              <span className="offer-benefit">{benefits[code]}</span>
              <small className="offer-count">
                {free && plan.unlimited_readings ? (
                  "Безлимитные расклады на время тестирования"
                ) : unlimited ? (
                  <>
                    Безлимитные расклады и нумерология.
                    <br />
                    <b>Медиум: до {plan.gpt_limit} ответов в день</b>
                  </>
                ) : (
                  `${count(plan.limit)} ${free ? "в месяц" : "в день"}`
                )}
              </small>
            </button>
            <div
              id={`plan-${code}`}
              className="offer-description"
              hidden={!expanded}
            >
              <p>
                {unlimited
                  ? "Опишите ситуацию своими словами. Медиум разберёт три карты и ответит на уточнения. Каждый ответ учитывается отдельно. История остаётся доступной после окончания подписки."
                  : free || code === "BASIC"
                    ? "Выберите вопрос по теме, например о работе или отношениях. Вытяните три карты и сразу прочитайте их значения."
                    : "Помимо раскладов по темам доступна нумерология по дате рождения. Личный вопрос Медиуму входит только в Unlimited."}
              </p>
              {unlimited && (
                <p>
                  Например: «Как обсудить повышение, если я недавно в команде?»
                  Ответы даёт программа, а не человек. При исчерпании общего
                  бюджета возможна пауза.
                </p>
              )}
              {m.demo_plans && !current && (
                <button
                  className="secondary full"
                  onClick={() => invoice(code)}
                >
                  Попробовать {code} в демо
                </button>
              )}
              {!m.demo_plans && !free && !price && (
                <p className="plan-message">
                  {unlimited && !m.gpt.ready
                    ? "Медиум временно недоступен. Продажи Unlimited приостановлены."
                    : "Покупка этого тарифа пока недоступна."}
                </p>
              )}
              {!!price && !free && !m.demo_plans && (
                <>
                  {m.plan !== "FREE" && (
                    <p className="purchase-warning">
                      {current
                        ? "Продление добавит 30 дней, но не обновит сегодняшний лимит."
                        : `После оплаты ${code} сразу заменит ${m.plan}. Остаток срока не переносится, использованные сегодня запросы учитываются.`}
                    </p>
                  )}
                  <button
                    className="primary full"
                    onClick={() => invoice(code)}
                  >
                    {current ? "Продлить" : "Выбрать"} на 30 дней · {price} ★
                  </button>
                  <small className="note">
                    Один платёж, без автопродления.
                  </small>
                </>
              )}
            </div>
          </div>
        );
      })}
      <p className="plan-footer">
        Карта дня и гороскоп бесплатны на любом тарифе.
      </p>
      <button className="secondary full" onClick={support}>
        <MessageCircle /> Помощь с оплатой
      </button>
    </div>
  );
}
