"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { formatCurrency, formatPercent } from "@/lib/format";

const STORAGE_KEY = "cash-limit-pct";
const DEFAULT_LIMIT = 5;

export default function CashLocation({ snapshot }: { snapshot: string }) {
  const { data } = useQuery({
    queryKey: ["cash-location", snapshot],
    queryFn: () => api.getCashLocation(snapshot),
    enabled: !!snapshot,
  });
  const [limit, setLimit] = useState(DEFAULT_LIMIT);

  useEffect(() => {
    try {
      const saved = Number(window.localStorage.getItem(STORAGE_KEY));
      if (saved > 0 && saved <= 100) setLimit(saved);
    } catch { /* storage unavailable: keep the default */ }
  }, []);

  const changeLimit = (value: number) => {
    if (!(value >= 0 && value <= 100)) return;
    setLimit(value);
    try { window.localStorage.setItem(STORAGE_KEY, String(value)); } catch { /* ignore */ }
  };

  if (!data || data.accounts.length === 0) return null;
  const flagged = data.accounts.filter(a => a.pct > limit);

  return (
    <div>
      <div className="flex items-start justify-between gap-4 mb-1 flex-wrap">
        <h2 className="font-[Lora,serif] text-xl text-warm-charcoal">Where the Cash Sits</h2>
        <label className="text-sm text-stone flex items-center gap-2">
          Flag accounts holding more than
          <input
            type="number" min={0} max={100} step={1} value={limit}
            onChange={e => changeLimit(Number(e.target.value))}
            className="w-16 rounded border border-cool-gray px-2 py-1 text-right text-warm-charcoal"
          />
          % cash
        </label>
      </div>
      <p className="text-sm text-stone mb-4">
        Cash is {formatPercent(data.cash_pct)} of the whole portfolio ({formatCurrency(data.cash_total)}), but the overall mix
        can look right while it is parked inside retirement accounts. Each figure below is cash as a share of its own
        bucket or account. The limit is only a reminder level for this page; it is not a target.
      </p>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-4">
        {data.buckets.map(b => (
          <div key={b.bucket} className="rounded-lg border border-cool-gray p-4">
            <div className="text-xs uppercase tracking-wide text-stone">{b.bucket}</div>
            <div className="text-2xl font-[Lora,serif] text-warm-charcoal">{formatPercent(b.pct)}</div>
            <div className="text-sm text-stone">
              {formatCurrency(b.cash)} cash of {formatCurrency(b.total)}
            </div>
          </div>
        ))}
      </div>

      <div className="overflow-x-auto rounded-lg border border-cool-gray">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-cool-white">
              <th className="text-left px-4 py-3 font-semibold text-stone">Bank</th>
              <th className="text-left px-4 py-3 font-semibold text-stone">Account</th>
              <th className="text-left px-4 py-3 font-semibold text-stone">Owner</th>
              <th className="text-left px-4 py-3 font-semibold text-stone">Bucket</th>
              <th className="text-right px-4 py-3 font-semibold text-stone">Cash</th>
              <th className="text-right px-4 py-3 font-semibold text-stone">Account value</th>
              <th className="text-right px-4 py-3 font-semibold text-stone">Cash %</th>
            </tr>
          </thead>
          <tbody>
            {data.accounts.map(a => {
              const over = a.pct > limit;
              return (
                <tr key={a.account} className={`border-t border-cool-gray ${over ? "bg-amber-50" : ""}`}>
                  <td className="px-4 py-2.5">{a.institution || "—"}</td>
                  <td className="px-4 py-2.5 font-medium">
                    {a.account}
                    {a.last4 ? <span className="text-stone text-xs ml-1">…{a.last4}</span> : null}
                    <span className="text-stone text-xs ml-2">{a.account_type}</span>
                  </td>
                  <td className="px-4 py-2.5">{a.owner || "—"}</td>
                  <td className="px-4 py-2.5 text-stone">{a.bucket}</td>
                  <td className="px-4 py-2.5 text-right">{formatCurrency(a.cash)}</td>
                  <td className="px-4 py-2.5 text-right text-stone">{formatCurrency(a.total)}</td>
                  <td className={`px-4 py-2.5 text-right ${over ? "font-semibold text-coral" : "text-stone"}`}>
                    {formatPercent(a.pct)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-stone mt-2">
        {flagged.length === 0
          ? `No account holds more than ${limit}% cash.`
          : `${flagged.length} account${flagged.length > 1 ? "s" : ""} above ${limit}%, holding ${formatCurrency(flagged.reduce((s, a) => s + a.cash, 0))} of cash.`}
      </p>
    </div>
  );
}
