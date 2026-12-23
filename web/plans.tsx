import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronDown,
  Gift,
  Heart,
  Layers3,
  Orbit,
  Sparkles,
} from "lucide-react";
import { Account, GuideExample, api } from "./client";
import { GuidedReading } from "./guide";

export interface PlanGoal {
  spread?: string;
  question?: string;
  gpt?: boolean;
  more?: boolean;
}

const order = ["FREE", "DAY", "BASIC", "PREMIUM", "VIP"];
const extended = (key: string) => key === "PREMIUM" || key === "VIP";
const benefits: Record<string, string> = {
  Совместимость:
    "Почему даже приятный сюрприз может закончиться спором? По двум датам подберём ситуацию из жизни пары, фразу для разговора и задание на двоих.",
  Нумерология:
    "Как применить число пути и число дня в жизни? Вы получите пример и короткое задание. Если в профиле есть имя, увидите и его значение.",
  "Пять карт":
    "Посмотрите на ситуацию с пяти сторон: что происходит, что можно упустить, где препятствие, как всё может развиваться и с чего начать.",
  Отношения:
    "Пять карт помогут обсудить чувства, сильные стороны и трудности в паре. Это повод задать вопрос, а не способ узнать чужие мысли.",
  Неделя:
    "По одной карте на каждый день. Сохраните весь расклад и возвращайтесь к нему в течение недели без новых списаний.",
};

function Example({ spread, withGpt }: { spread: string; withGpt: boolean }) {
  const [open, toggle] = useState(false);
  const sample = useQuery({
    queryKey: ["example", spread],
    queryFn: () => api<GuideExample>("example/" + encodeURIComponent(spread)),
    enabled: open,
    staleTime: Infinity,
    retry: false,
  });
  return (
    <details
      className="plan-terms"
      onToggle={(e) => toggle(e.currentTarget.open)}
    >
      <summary>
        Посмотреть пример бесплатно
        <ChevronDown />
      </summary>
      <small>Пример на вымышленных данных. Не ваш результат.</small>
      {sample.data ? (
        <>
          <GuidedReading r={sample.data} preview />
          {withGpt && spread === "Совместимость" && (
            <div className="sample-followup">
              <strong>Что изменит ваше уточнение?</strong>
              <p>
                «Я узнаю график смен только в пятницу. Как договориться о
                свидании заранее?»
              </p>
              <strong>Пример ответа GPT</strong>
              <p>
                Договоритесь о времени, когда вы сможете выбрать день: «Давай по
                пятницам до шести я буду присылать тебе два свободных вечера. А
                ты выберешь один и придумаешь сюрприз?»
              </p>
              <small>
                Пример бесплатный. Свой вопрос после разбора стоит 1 ответ GPT.
              </small>
            </div>
          )}
        </>
      ) : sample.error ? (
        <button className="secondary" onClick={() => sample.refetch()}>
          Загрузить пример ещё раз
        </button>
      ) : (
        <div className="skeleton" />
      )}
    </details>
  );
}

function Difference({ gpt, withGpt }: { gpt: boolean; withGpt: boolean }) {
  if (!withGpt)
    return (
      <div className="plan-intro">
        <h2>Как работают обычные запросы?</h2>
        <p>
          Карта дня, гороскоп и дневник бесплатны. Расклад на готовый вопрос
          стоит 1 обычный запрос, даже если карт несколько.
        </p>
        <small>
          Для совместимости и нумерологии нужен Premium или VIP. Каждый разбор
          стоит 1 обычный запрос. Перечитывать можно бесплатно.
        </small>
      </div>
    );
  return (
    <div className="plan-intro">
      <h2>{gpt ? "Что добавит GPT?" : "Что даёт платный тариф?"}</h2>
      {!gpt && (
        <p>
          Карта дня и гороскоп бесплатны. На платном тарифе можно чаще делать
          расклады. Premium и VIP открывают ещё и совместимость.
        </p>
      )}
      <div className="plan-explainer">
        <BookOpen />
        <p>
          <b>Обычный запрос</b> — один расклад на готовый вопрос, даже если карт
          несколько. Текст из колоды, без GPT.
        </p>
        <Sparkles />
        <p>
          <b>Ответ GPT</b> — разбор вашего вопроса с учётом деталей. Например,
          как начать сложный разговор. Обычный запрос не тратится.
        </p>
      </div>
      <details className="plan-terms">
        <summary>
          Пример: одна карта, два ответа
          <ChevronDown />
        </summary>
        <div className="compare-sample">
          <img src="/cards/1.svg" alt="Маг" />
          <div>
            <strong>Карта дня · Маг</strong>
            <p>
              «Подумай, какие знания, инструменты и знакомства уже в твоём
              распоряжении».
            </p>
            <strong>Ваш вопрос к этой карте</strong>
            <p>
              «Хочу вернуться к рисованию после перерыва. Боюсь, что уже не
              умею. С чего начать?»
            </p>
            <strong>Пример ответа GPT</strong>
            <p>
              У Мага инструменты уже на столе. Возьмите знакомый карандаш и
              нарисуйте кружку за пять минут. Не сравнивайте с прежними
              работами. Отметьте, какой штрих снова принёс удовольствие.
            </p>
          </div>
        </div>
        <small>
          Это пример, GPT не запускался. Чтобы получить свой ответ, выберите
          «Уточнить» под картой дня.
        </small>
      </details>
    </div>
  );
}

function Balance({ m, claim }: { m: Account; claim: () => void }) {
  const zone = m.profile.zone || "UTC";
  return (
    <div className="plan-wallet">
      <details className="plan-terms">
        <summary>
          <span>
            Ваш тариф · {m.plan}
            <small>
              Обычных осталось: {m.left}
              {m.gpt.paid && ` · GPT: ${m.gpt.left} из ${m.gpt.limit}`}
            </small>
          </span>
          <ChevronDown />
        </summary>
        <p>
          По тарифу: {m.funds.plan}. Бонусных: {m.funds.bonus}. Купленных
          отдельно: {m.funds.purchased}. Бонусы не дают ответов GPT.
        </p>
        <p>
          {m.plan === "DAY"
            ? "Лимиты на весь срок с момента оплаты. В полночь они не обновляются."
            : `Лимит по тарифу обновляется ${m.plan === "FREE" ? "1-го числа месяца" : "каждый день"} в 00:00 (${zone}).`}
        </p>
        {m.expires && (
          <p>
            Действует до{" "}
            {new Date(m.expires).toLocaleString("ru", {
              timeZone: zone,
              day: "numeric",
              month: "long",
              year: "numeric",
              hour: "2-digit",
              minute: "2-digit",
            })}{" "}
            ({zone}).
          </p>
        )}
      </details>
      {!m.bonus_claimed && (
        <button className="secondary full" onClick={claim}>
          <Gift />
          Бонус дня · +1 обычный запрос
        </button>
      )}
    </div>
  );
}

function allowance(n: number, gpt: boolean) {
  const count = new Intl.PluralRules("ru").select(n);
  const forms = gpt
    ? ["ответ GPT", "ответа GPT", "ответов GPT"]
    : ["обычный запрос", "обычных запроса", "обычных запросов"];
  return `${n} ${forms[count === "one" ? 0 : count === "few" ? 1 : 2]}`;
}

function scenario(key: string, gpt: number, goal: PlanGoal) {
  if (key === "FREE")
    return "Выберите одну или три карты либо «Да или нет». В недавних видны последние 3 результата. Важное можно оставить в избранном или в заметках.";
  if (key === "DAY")
    return gpt
      ? "Задайте свой вопрос о предстоящей встрече или уточните смысл карты дня. Ответ GPT останется в истории после окончания пропуска."
      : "Пока GPT недоступен, можно делать обычные расклады и перечитывать сохранённые ответы.";
  if (key === "BASIC")
    return gpt
      ? "Сегодня разберите рабочую ситуацию, завтра уточните следующий шаг по тем же картам. Доступны базовые расклады и до 100 недавних результатов."
      : "Одна карта, три карты или «Да или нет» каждый день. В недавних доступно до 100 результатов.";
  if (key === "VIP")
    return gpt >= 4
      ? "Например, утром разберите разговор о работе, вечером — планы в паре. Задайте по уточнению к обоим ответам. На это уйдёт 4 ответа GPT."
      : "Все возможности Premium. Если каждый день нужны несколько раскладов, сравните, сколько запросов вы получите.";
  if (goal.spread === "Совместимость" && gpt)
    return "Сам разбор работает без GPT. Если узнаете свою ситуацию, можно уточнить: «Мы часто ссоримся из-за планов на выходные. Как предложить другой вариант без обиды?»";
  if (gpt >= 3)
    return "Можно за вечер задать свой вопрос, уточнить ответ и получить три шага по тем же картам. Это 3 ответа GPT, без расхода обычных запросов.";
  return "Помимо базовых раскладов доступны «Отношения», «Пять карт», «Неделя», совместимость и нумерология.";
}

function offerName(key: string, gpt: number) {
  switch (key) {
    case "FREE":
      return "Выбирать готовые вопросы";
    case "DAY":
      return gpt ? "Попробовать свой вопрос" : "Доступ на 24 часа";
    case "BASIC":
      return gpt
        ? "Задавать свой вопрос каждый день"
        : "Базовые расклады каждый день";
    case "PREMIUM":
      return "Все расклады, совместимость и нумерология";
    default:
      return "Разбирать несколько тем в день";
  }
}

function PlanCard({
  m,
  code,
  goal,
  expanded,
  choose,
  invoice,
}: {
  m: Account;
  code: string;
  goal: PlanGoal;
  expanded: boolean;
  choose: () => void;
  invoice: (code: string) => void;
}) {
  const current = code === m.plan;
  const plan = m.plans[code];
  const free = code === "FREE";
  const day = code === "DAY";
  const gpt = m.demo_plans || m.gpt.ready ? plan.gpt_limit : 0;
  const cost = m.stars[code];
  const duration = day ? "24 часа" : `${m.plan_days[code]} дней`;
  const period = free ? "в месяц" : day ? "за весь срок" : "в день";
  const name = day ? "24 часа" : code;
  const renew = m.plan !== "FREE" && current;
  const replace = m.plan !== "FREE" && !current;
  const compare =
    code === "VIP" ? "PREMIUM" : code === "PREMIUM" ? "BASIC" : null;
  const baseline =
    compare && (m.stars[compare] || m.plan === compare || m.demo_plans)
      ? m.plans[compare]
      : undefined;
  const gains: string[] = [];
  if (baseline && plan.limit > baseline.limit)
    gains.push(allowance(plan.limit - baseline.limit, false));
  if (baseline && gpt > baseline.gpt_limit)
    gains.push(allowance(gpt - baseline.gpt_limit, true));
  const price = free
    ? "Бесплатно"
    : cost
      ? `${cost} ★`
      : m.demo_plans
        ? `≈ ${plan.rub} ₽`
        : "";
  return (
    <div
      className={`offer${expanded ? " selected" : ""}${current ? " current" : ""}`}
      data-plan={code}
    >
      <button
        onClick={(e) => {
          const card = e.currentTarget.parentElement;
          choose();
          if (!expanded)
            requestAnimationFrame(() =>
              card?.scrollIntoView({ block: "nearest" }),
            );
        }}
        className="offer-label"
        aria-expanded={expanded}
        aria-controls={`offer-${code}`}
      >
        <span className="offer-name">
          <b>{name}</b>
          {current && <span className="tag">Ваш</span>}
        </span>
        <span className="offer-price">
          {price}
          {!free && !day && (
            <small>
              {price ? "за " : ""}
              {duration}
            </small>
          )}
        </span>
        <ChevronDown />
        <span className="offer-benefit">{offerName(code, gpt)}</span>
        <small className="offer-count">
          {allowance(plan.limit, false)}
          {gpt > 0 && <b> + {allowance(gpt, true)}</b>} {period}
        </small>
      </button>
      <div
        id={`offer-${code}`}
        className="offer-description"
        hidden={!expanded}
      >
        {gains.length > 0 && (
          <strong className="offer-gain">
            {code === "VIP" && "Те же практики, что в Premium. "}
            Сверх лимита {compare}: {gains.join(" и ")} в день.
          </strong>
        )}
        <p>{scenario(code, gpt, goal)}</p>
        {extended(code) && (
          <small>
            <Check />
            Все практики, включая расклад на неделю, и до 100 недавних
            результатов.
          </small>
        )}
        {day && (
          <small>
            Базовые расклады. Отсчёт с момента оплаты, без обновления в полночь.
          </small>
        )}
        {gpt > 0 && (
          <small>
            Одно уточнение или весь план из трёх шагов — 1 ответ GPT.
            Перечитывать можно бесплатно.
          </small>
        )}
        {!free && !day && !gpt && (
          <small>
            {current && plan.gpt_limit
              ? "Новые ответы GPT временно недоступны."
              : "Сейчас в этот тариф не входят ответы GPT."}
          </small>
        )}
        {m.demo_plans && !current && (
          <button className="secondary full" onClick={() => invoice(code)}>
            Попробовать {code} в демо
          </button>
        )}
        {!!cost && (
          <>
            {renew && (
              <p className="purchase-warning">
                Продление добавит {duration} к сроку, но не обновит сегодняшний
                лимит.
              </p>
            )}
            {replace && (
              <p className="purchase-warning">
                После оплаты {name} сразу заменит {m.plan}. Оставшийся срок не
                переносится.
                {m.plan !== "DAY" &&
                  " Уже использованные сегодня запросы учитываются и на новом тарифе."}
              </p>
            )}
            <button className="primary full" onClick={() => invoice(code)}>
              {renew ? "Продлить" : "Выбрать"} на {duration} · {cost} ★
            </button>
            <small className="note">
              Один платёж в Telegram Stars, без автопродления.
            </small>
          </>
        )}
      </div>
    </div>
  );
}

export function Plans({
  m,
  invoice,
  goal,
  claim,
  resume,
}: {
  m: Account;
  invoice: (plan: string) => void;
  goal: PlanGoal;
  claim: () => void;
  resume: () => void;
}) {
  const [choice, select] = useState<string | null>();
  const [compareAll, compare] = useState(false);
  const { spread, gpt, more } = goal;
  const premium = !!spread && !m.basic_spreads.includes(spread);
  const canContinue =
    (spread || gpt) &&
    (!premium || extended(m.plan)) &&
    (gpt ? m.ai : m.left > 0);
  const available = order.filter(
    (code) =>
      m.plans[code] &&
      (m.demo_plans || m.stars[code] || m.plan === code || code === "FREE"),
  );
  const withGpt =
    (m.demo_plans || m.gpt.ready) &&
    available.some(
      (k) =>
        m.plans[k].gpt_limit > 0 && (m.demo_plans || m.stars[k] || m.gpt.paid),
    );
  const outOfGpt = gpt && m.gpt.paid && !m.gpt.left;
  const usedDaily = m.plan !== "FREE" && m.plan !== "DAY";
  const offers = compareAll
    ? available
    : available.filter(
        (k) =>
          (!premium || extended(k)) &&
          (!spread ||
            gpt ||
            m.plans[k].limit ||
            m.funds.bonus ||
            m.funds.purchased) &&
          (!gpt || (m.plans[k].gpt_limit && (m.gpt.ready || m.demo_plans))) &&
          (!outOfGpt || !usedDaily || m.plans[k].gpt_limit > m.gpt.limit),
      );
  const initial = offers.find((k) => {
    if (more && !canContinue)
      return (
        k !== "FREE" &&
        k !== m.plan &&
        (!usedDaily || m.plans[k].limit > m.plans[m.plan].limit)
      );
    if (outOfGpt)
      return k !== m.plan && (!usedDaily || m.plans[k].gpt_limit > m.gpt.limit);
    return k === (m.plan === "FREE" ? "DAY" : m.plan);
  });
  const selected =
    choice === null || (choice && offers.includes(choice))
      ? choice
      : initial ||
        (more ? m.plan : offers.find((k) => k !== "FREE") || offers[0]);
  const Icon =
    spread === "Совместимость"
      ? Heart
      : spread === "Нумерология"
        ? Orbit
        : Layers3;
  const priced = offers.some((k) => !!m.stars[k]);
  const walletFirst =
    (!premium && !gpt) || more || canContinue || (gpt && m.gpt.paid);
  return (
    <div className="plans">
      {canContinue ? (
        <div className="plan-intro">
          <h2>Можно продолжить</h2>
          <p>
            Ваш тариф — {m.plan}.{" "}
            {gpt
              ? "GPT запустится только после подтверждения."
              : "Обычных запросов осталось: " + m.left + "."}
          </p>
          <button className="primary full" onClick={resume}>
            {spread || "Вернуться к вопросу"}
            <ArrowRight />
          </button>
        </div>
      ) : more && (!premium || extended(m.plan)) ? (
        <div className="plan-intro">
          <h2>Обычные запросы закончились</h2>
          <p>
            Карта дня, гороскоп и чтение истории по-прежнему бесплатны.{" "}
            {m.bonus_claimed
              ? "Ещё один бонус можно получить завтра."
              : "Для следующего расклада можно взять бонус дня."}
          </p>
        </div>
      ) : premium && spread ? (
        <div className="plan-intro">
          <h2>
            <Icon />
            {spread}
          </h2>
          <p>{benefits[spread]}</p>
          <small>
            {gpt
              ? withGpt
                ? "1 ответ GPT за весь расклад."
                : "Свой вопрос сейчас недоступен. Можно выбрать готовый вопрос без GPT."
              : "Нужен Premium или VIP · 1 обычный запрос, без GPT."}
          </small>
          {(spread === "Совместимость" || spread === "Нумерология") && (
            <Example spread={spread} withGpt={withGpt} />
          )}
        </div>
      ) : (
        <Difference gpt={!!gpt} withGpt={withGpt} />
      )}
      {walletFirst && <Balance m={m} claim={claim} />}
      {outOfGpt && (
        <p className="plan-message">
          {!m.gpt.limit
            ? "В ваш тариф не входят ответы GPT."
            : m.plan === "DAY"
              ? "Ответы GPT на 24 часа использованы."
              : `Лимит GPT обновится в 00:00 (${m.profile.zone || "UTC"}), пока действует тариф. Продление не добавляет ответов сегодня.`}
        </p>
      )}
      {m.demo_plans ? (
        <small className="plan-message">
          Демо · Цены для примера. Оплата и отправка в GPT отключены.
        </small>
      ) : !priced && !canContinue ? (
        <p className="plan-message">
          Покупка сейчас недоступна. Карта дня и гороскоп остаются бесплатными.
        </p>
      ) : !m.gpt.ready && priced ? (
        <p className="plan-message">
          GPT временно недоступен. Сейчас можно оплатить только обычные
          практики.
        </p>
      ) : null}
      {offers.length > 0 && (
        <>
          <h2 className="offers-title">
            {compareAll
              ? "Все тарифы"
              : premium
                ? "Подходящие тарифы"
                : gpt
                  ? "Тарифы с GPT"
                  : "Выберите свой ритм"}
          </h2>
          {offers.map((code) => (
            <PlanCard
              key={code}
              m={m}
              code={code}
              goal={goal}
              expanded={selected === code}
              choose={() => select(selected === code ? null : code)}
              invoice={invoice}
            />
          ))}
        </>
      )}
      {(premium || gpt) && available.length > 0 && !canContinue && (
        <button
          className="all-plans"
          onClick={() => {
            select(undefined);
            compare(!compareAll);
            window.scrollTo(0, 0);
          }}
        >
          {compareAll ? "Показать подходящие тарифы" : "Сравнить все тарифы"}
          <ArrowRight />
        </button>
      )}
      {!walletFirst && <Balance m={m} claim={claim} />}
      <small className="plan-footer">
        Карта дня, гороскоп, библиотека и личные заметки бесплатны на любом
        тарифе. Для помощи с оплатой напишите боту /paysupport.
      </small>
    </div>
  );
}
