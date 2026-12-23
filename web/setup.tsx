import React, { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import tg from "@twa-dev/sdk";
import { ArrowRight, Check, ChevronLeft, Sparkles } from "lucide-react";
import { Account, Interview, api, haptic, inTelegram } from "./client";

export function InterviewScreen({ m, step }: { m: Account; step: Interview }) {
  const client = useQueryClient();
  const [error, tell] = useState("");
  const [busy, wait] = useState(false);
  const sending = useRef(false);
  const { stage, token } = step;
  const intro = stage === "intro";
  const review = stage === "review";
  const text = stage === "name" || stage === "birth" || stage === "zone";
  const [input, edit] = useState(
    stage === "zone" && step.current === "UTC" ? "Гринвич" : step.current,
  );
  const percent = (100 * step.index) / (step.total + 1);
  async function send(action: string, value = "") {
    if (sending.current) return;
    sending.current = true;
    wait(true);
    tell("");
    try {
      const { step: next } = await api<{ step: Interview | null }>(
        "onboarding",
        "POST",
        { token, action, value },
      );
      haptic();
      if (next) {
        client.setQueryData<Account>(
          ["me"],
          (old) => old && { ...old, onboarding: next },
        );
      } else {
        await client.invalidateQueries(
          { queryKey: ["me"] },
          { throwOnError: true },
        );
      }
    } catch (e) {
      tell(e instanceof Error ? e.message : "Не удалось сохранить ответ.");
      await client.invalidateQueries({ queryKey: ["me"] });
    } finally {
      sending.current = false;
      wait(false);
    }
  }
  useEffect(() => {
    window.scrollTo(0, 0);
    if (!inTelegram || !tg.isVersionAtLeast("6.1")) return;
    if (intro) {
      tg.BackButton.hide();
      return;
    }
    const back = () => void send("back");
    tg.BackButton.show().onClick(back);
    return () => {
      tg.BackButton.offClick(back);
      tg.BackButton.hide();
    };
  }, [token]);
  return (
    <main className="interview">
      <div className={"setup-card" + (intro ? " intro" : "")}>
        <div className="setup-art" aria-hidden="true">
          <img src="/back.svg" alt="" />
          <img src="/back.svg" alt="" />
          <img src="/back.svg" alt="" />
        </div>
        <fieldset disabled={busy} aria-busy={busy}>
          <div className="setup-meta">
            {!intro && (
              <button aria-label="Назад" onClick={() => send("back")}>
                <ChevronLeft />
              </button>
            )}
            <span>
              {intro
                ? "Аркана"
                : review
                  ? "Ваш профиль"
                  : `Шаг ${step.index} из ${step.total}`}
            </span>
            {!intro && !review && (
              <button onClick={() => send("skip")}>Пропустить</button>
            )}
          </div>
          {!intro && (
            <div className="setup-track">
              <i style={{ width: `${percent}%` }} />
            </div>
          )}
          <h1 aria-live="polite">{step.title}</h1>
          {intro && (
            <p className="setup-benefit">
              Карта дня и гороскоп бесплатны.{" "}
              {m.plans.FREE.unlimited_readings
                ? "На время тестирования расклады по темам на Free без ограничений."
                : `Запросов в месяц на Free: ${m.plans.FREE.limit}.`}
            </p>
          )}
          <p>
            {stage === "name" && !step.current
              ? "Напишите имя или псевдоним. Его можно будет изменить."
              : step.hint}
          </p>
          {intro && (
            <button className="primary full" onClick={() => send("start")}>
              <Sparkles />
              Начать анкету
            </button>
          )}
          {text && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                send("answer", input);
              }}
            >
              <input
                autoComplete={stage === "name" ? "given-name" : "off"}
                aria-label={step.title}
                type={stage === "birth" ? "date" : "text"}
                maxLength={64}
                required
                min="1900-01-01"
                max={m.today}
                placeholder={
                  stage === "zone" ? "Например, Asia/Tokyo" : "Ваше имя"
                }
                value={input}
                onChange={(e) => edit(e.target.value)}
              />
              <button className="primary full" disabled={!input.trim()}>
                Дальше <ArrowRight />
              </button>
            </form>
          )}
          {!intro && !review && (!text || stage === "zone") && (
            <div className={`setup-choices ${stage}`}>
              {step.options.map((o) => (
                <button
                  key={o.value}
                  aria-pressed={o.value === step.current}
                  onClick={() => send("answer", o.value)}
                >
                  {o.label}
                  {o.value === step.current && <Check />}
                </button>
              ))}
            </div>
          )}
          {review && (
            <>
              {Object.entries(step.summary).map(([key, value]) => (
                <div className="fact" key={key}>
                  <span>{key}</span>
                  {value}
                </div>
              ))}
              <button className="primary full" onClick={() => send("save")}>
                <Check />
                Сохранить профиль
              </button>
            </>
          )}
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <button className="setup-exit" onClick={() => send("exit")}>
            {intro ? "Сразу к картам" : "Выйти без сохранения"}
          </button>
        </fieldset>
      </div>
    </main>
  );
}

export function Portrait({ m }: { m: Account }) {
  const p = m.portrait;
  if (!p) return null;
  const years =
    p.age % 100 >= 11 && p.age % 100 <= 14
      ? "лет"
      : p.age % 10 === 1
        ? "год"
        : [2, 3, 4].includes(p.age % 10)
          ? "года"
          : "лет";
  return (
    <div className="portrait">
      <div>
        <small>Ваш знак</small>
        <h2>{p.sign}</h2>
        <span>
          {p.element} · {p.age} {years}
        </span>
      </div>
      <div>
        <b>{p.path}</b>
        <small>Число пути</small>
      </div>
    </div>
  );
}
