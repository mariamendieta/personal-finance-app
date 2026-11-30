"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { formatCurrency, formatPercent } from "@/lib/format";
import MetricCard from "@/components/layout/MetricCard";

const WINDOW_LABELS: Record<string, string> = { "3": "Last 3 months", "6": "Last 6 months", "12": "Last 12 months" };

function monthLabel(iso: string | null) {
  if (!iso) return "";
  const [y, m] = iso.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString("en-US", { month: "short", year: "numeric" });
}

export default function HouseholdPage() {
  const { data: config } = useQuery({ queryKey: ["config"], queryFn: api.getConfig });
  const { data, isLoading, isError } = useQuery({ queryKey: ["household"], queryFn: api.getHousehold });
  const [windowKey, setWindowKey] = useState("12");

  const familyName = config?.family_name || "Woffieta Family";
  const w = data?.cashflow.windows[windowKey];

  return (
    <div>
      <div className="pb-2 mb-6 border-b-[3px]"
        style={{ borderImage: "linear-gradient(90deg, #1B4965 0%, #2D6A4F 50%, #52B788 100%) 1" }}>
        <h1 className="font-[Cormorant_Garamond,serif] text-[2.4rem] font-normal text-warm-charcoal leading-tight">{familyName}</h1>
        <p className="text-[0.85rem] font-light text-stone tracking-[0.1em] uppercase">Household</p>
      </div>

      {isLoading && <p className="text-stone">Loading household picture...</p>}
      {isError && <p className="text-coral">Could not load the household picture.</p>}

      {data && (
        <>
          {data.gaps.length > 0 && (
            <div className="mb-8 rounded-lg border border-marigold/50 bg-marigold/10 px-4 py-3 text-sm text-warm-charcoal">
              <p className="font-semibold mb-1">What this view is missing or approximating</p>
              <ul className="list-disc ml-5">{data.gaps.map((g, i) => <li key={i}>{g}</li>)}</ul>
            </div>
          )}

          <h2 className="font-[Lora,serif] text-xl text-warm-charcoal mb-4">Net worth</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-3">
            <MetricCard label="Financial assets" value={formatCurrency(data.net_worth.financial_assets)} accent="azul"
              note={`Investments (${data.assets.investments.snapshot}) plus bank cash`} />
            <MetricCard label="Debt" value={formatCurrency(data.net_worth.debt)} accent="coral" note="Principal balances (the lease has none)" />
            <MetricCard label="Financial assets minus debt" value={formatCurrency(data.net_worth.financial_net_of_debt)} accent="verde"
              note={data.net_worth.including_home === null ? "Excludes the home, which has no value on file" : undefined} />
            <MetricCard label="Net worth including home"
              value={data.net_worth.including_home === null ? "Not available" : formatCurrency(data.net_worth.including_home)}
              accent="azul"
              note={data.assets.home ? `Home ${formatCurrency(data.assets.home.value)} (${data.assets.home.as_of ?? "undated"})` : "Add a home value in household.json"} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 mt-8 mb-10">
            <div>
              <h3 className="font-semibold text-warm-charcoal mb-2">Investments</h3>
              <table className="w-full text-sm border border-cool-gray rounded-lg overflow-hidden">
                <tbody>
                  <tr className="border-b border-cool-gray"><td className="px-3 py-2">Retirement</td><td className="px-3 py-2 text-right">{formatCurrency(data.assets.investments.retirement)}</td></tr>
                  <tr className="border-b border-cool-gray"><td className="px-3 py-2">Taxable</td><td className="px-3 py-2 text-right">{formatCurrency(data.assets.investments.taxable)}</td></tr>
                  {data.assets.investments.unknown > 0 && (
                    <tr className="border-b border-cool-gray"><td className="px-3 py-2">Unknown type</td><td className="px-3 py-2 text-right">{formatCurrency(data.assets.investments.unknown)}</td></tr>
                  )}
                  <tr className="bg-cool-white font-semibold"><td className="px-3 py-2">Total</td><td className="px-3 py-2 text-right">{formatCurrency(data.assets.investments.total)}</td></tr>
                </tbody>
              </table>

              <h3 className="font-semibold text-warm-charcoal mt-6 mb-2">Bank cash</h3>
              <table className="w-full text-sm border border-cool-gray rounded-lg overflow-hidden">
                <tbody>
                  {data.assets.bank_cash.accounts.map(b => (
                    <tr key={b.account} className="border-b border-cool-gray">
                      <td className="px-3 py-2">{b.account}
                        <span className={`ml-2 text-xs ${b.days_old > 14 ? "text-marigold" : "text-stone"}`}>as of {b.as_of}{b.days_old > 14 ? ` · ${b.days_old} days old` : ""}</span>
                      </td>
                      <td className="px-3 py-2 text-right">{formatCurrency(b.balance)}</td>
                    </tr>
                  ))}
                  <tr className="bg-cool-white font-semibold"><td className="px-3 py-2">Total</td><td className="px-3 py-2 text-right">{formatCurrency(data.assets.bank_cash.total)}</td></tr>
                </tbody>
              </table>
            </div>

            <div>
              <h3 className="font-semibold text-warm-charcoal mb-2">Debt</h3>
              <table className="w-full text-sm border border-cool-gray rounded-lg overflow-hidden">
                <tbody>
                  {data.liabilities.items.map(i => (
                    <tr key={i.name} className="border-b border-cool-gray">
                      <td className="px-3 py-2">{i.name}{i.last4 ? ` (…${i.last4})` : ""}
                        {i.amount_due !== undefined && <span className="ml-2 text-xs text-stone">next payment {formatCurrency(i.amount_due, 2)}{i.payment_due_date ? ` on ${i.payment_due_date}` : ""}</span>}
                      </td>
                      <td className="px-3 py-2 text-right">{i.principal_balance === null ? "no principal" : formatCurrency(i.principal_balance)}</td>
                    </tr>
                  ))}
                  <tr className="bg-cool-white font-semibold"><td className="px-3 py-2">Total principal</td><td className="px-3 py-2 text-right">{formatCurrency(data.liabilities.total)}</td></tr>
                </tbody>
              </table>
            </div>
          </div>

          <hr className="border-cool-gray mb-8" />

          <div className="flex flex-wrap items-center gap-3 mb-4">
            <h2 className="font-[Lora,serif] text-xl text-warm-charcoal mr-2">Cash flow</h2>
            {Object.keys(data.cashflow.windows).map(k => (
              <button key={k} onClick={() => setWindowKey(k)}
                className={`px-3 py-1.5 text-sm rounded border ${windowKey === k ? "bg-azul text-white border-azul" : "bg-white text-stone border-stone"}`}>
                {WINDOW_LABELS[k] ?? `${k} months`}
              </button>
            ))}
            {data.cashflow.last_complete_month && <span className="text-sm text-stone">through {monthLabel(data.cashflow.last_complete_month)}</span>}
          </div>
          {w ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-3">
              <MetricCard label="Income" value={formatCurrency(w.income)} accent="verde" note="Includes one-off items such as wires and reimbursements" />
              <MetricCard label="Spending" value={formatCurrency(w.spending)} accent="coral" note={`${formatCurrency(w.avg_monthly_spending)} a month on average`} />
              <MetricCard label="Net (income minus spending)" value={formatCurrency(w.net)} accent={w.net >= 0 ? "verde" : "coral"} />
              <MetricCard label="Savings rate" value={w.savings_rate === null ? "—" : formatPercent(w.savings_rate)} accent={(w.savings_rate ?? 0) >= 0 ? "verde" : "coral"}
                note="Net divided by income" />
            </div>
          ) : <p className="text-stone">No cash-flow data.</p>}

          <hr className="border-cool-gray my-8" />

          <h2 className="font-[Lora,serif] text-xl text-warm-charcoal mb-1">Runway</h2>
          <p className="text-sm text-stone mb-4">
            Liquid cash (bank balances plus cash and money market in taxable investment accounts) divided by average monthly spending over the last 6 months, assuming no income. Retirement accounts are not counted.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-10">
            <MetricCard label="Liquid cash" value={formatCurrency(data.liquidity.liquid_total)} accent="azul"
              note={`${formatCurrency(data.liquidity.bank_cash)} bank + ${formatCurrency(data.liquidity.taxable_cash)} in taxable accounts`} />
            <MetricCard label="Average monthly spending (6 months)" value={formatCurrency(data.liquidity.avg_monthly_spending_6m)} accent="coral" />
            <MetricCard label="Runway" value={data.liquidity.runway_months === null ? "—" : `${data.liquidity.runway_months} months`} accent="verde" note="All liquid cash" />
            <MetricCard label="Runway, bank cash only" value={data.liquidity.runway_months_bank_only === null ? "—" : `${data.liquidity.runway_months_bank_only} months`} accent="azul" />
          </div>
        </>
      )}
    </div>
  );
}
