import React from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, RefreshCw } from "lucide-react";
import type { Run } from "./account";
import type { GptStats } from "./gpt";
import { Account, api } from "./client";

export const sections = {
  analytics: "Обзор",
  users: "Пользователи",
  billing: "Платежи",
  support: "Обращения",
  plans: "Тарифы",
  content: "Вопросы",
  gpt: "Бюджет Медиума",
  tracking: "Ссылки",
  team: "Команда",
  audit: "Журнал действий",
};
export const titles = {
  owner: "Владелец",
  admin: "Администратор",
  analyst: "Аналитик",
  finance: "Финансы",
  support: "Поддержка",
  editor: "Редактор",
  revoked: "Нет доступа",
};
export type Role = keyof typeof titles;
export type Area = keyof typeof sections;
export type Destination = { area: Area; uid?: number };
export interface Workspace {
  role: Role;
  uid: number;
  permissions: (Area | "bonus" | "export")[];
  gpt: GptStats;
  plans: Record<
    string,
    Omit<Account["plans"][string], "unlimited_readings"> & { stars?: number }
  >;
  plans_version: number;
  questions: Account["questions"];
  questions_version: number;
  stars: Record<string, number>;
  base_prices: Record<string, number>;
}
export interface Desk {
  me: Workspace;
  account: Account;
  run: Run;
  notify: (text: string) => void;
  go: (to: Destination) => void;
  change: (
    path: string,
    body: unknown,
    success: string,
    method?: string,
    after?: () => void,
  ) => void;
}
export interface Page<T> {
  items: T[];
  total: number;
  size: number;
  page: number;
}
export const number = (n: number) =>
  n.toLocaleString("ru", { maximumFractionDigits: 2 });
export const usd = (n: number) =>
  "$" +
  n.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 6,
  });
export const rate = (a: number, b: number) =>
  b ? `${number((100 * a) / b)}%` : "—";
export const when = (s?: string | null) =>
  s
    ? new Date(s).toLocaleString("ru", {
        day: "2-digit",
        month: "2-digit",
        year: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "UTC",
      })
    : "—";
export const today = (days = 0) =>
  new Date(Date.now() - days * 86400000).toISOString().slice(0, 10);
export function params(values: Record<string, string | number>) {
  const result = new URLSearchParams();
  for (const [k, v] of Object.entries(values))
    if (v !== "") result.set(k, String(v));
  return result.toString();
}
export function useStaff<T>(path: string) {
  return useQuery({
    queryKey: ["office", path],
    queryFn: () => api<T>(path ? "admin/" + path : "admin?compact=true"),
    gcTime: 0,
    retry: false,
    refetchInterval: path ? false : 45000,
  });
}
export function Loading({
  query,
}: {
  query: { error: Error | null; refetch: () => unknown };
}) {
  if (!query.error)
    return <div className="skeleton" role="status" aria-label="Загрузка" />;
  return (
    <div className="desk-card" role="alert">
      <p>{query.error.message}</p>
      <button className="secondary" onClick={() => query.refetch()}>
        <RefreshCw />
        Повторить
      </button>
    </div>
  );
}
export function Pager({
  data,
  change,
}: {
  data: Page<unknown>;
  change: (n: number) => void;
}) {
  if (data.total <= data.size && data.page === 1) return null;
  const pages = Math.ceil(data.total / data.size);
  return (
    <div className="desk-pager">
      <button
        className="secondary"
        disabled={data.page <= 1}
        aria-label="Предыдущая страница"
        onClick={() => change(data.page - 1)}
      >
        <ChevronLeft />
      </button>
      <small>
        {data.page} из {pages} · Всего {number(data.total)}
      </small>
      <button
        className="secondary"
        disabled={data.page >= pages}
        aria-label="Следующая страница"
        onClick={() => change(data.page + 1)}
      >
        <ChevronRight />
      </button>
    </div>
  );
}
export function Facts({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="desk-facts">
      {rows.map(([key, value]) => (
        <div key={key}>
          <dt>{key}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
