"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  LineChart, Line, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer, CartesianGrid,
} from "recharts";
import { api } from "@/lib/api";
import type { ReturnsSummary } from "@/lib/api";
import { formatCurrency } from "@/lib/format";
import MetricCard from "@/components/layout/MetricCard";

const WINDOWS = [
  { value: "ytd", label: "Year to date" },
  { value: "prev", label: "Since previous snapshot" },
  { value: "all", label: "Since first snapshot" },
];

const pct = (v: number | null) => (v === null ? "needs flows" : `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`);
const money = (v: number | null) => (v === null ? "—" : formatCurrency(v));
const tone = (v: number | null) => (v === null || v === 0 ? "text-stone" : v > 0 ? "text-verde-hoja" : "text-coral");

function Row({ label, s, sub, indent = false }: { label: string; s: ReturnsSummary; sub?: string; indent?: boolean }) {
  return (
    <tr className={`border-t border-cool-gray ${indent ? "" : "bg-cool-white/40 font-semibold"}`}>
      <td className="px-3 py-2" style={{ paddingLeft: indent ? 28 : 12 }}>
        {label}
        {sub && <span className="text-stone font-normal text-xs ml-2">{sub}</span>}
      </td>
      <td className="px-3 py-2 text-right">{formatCurrency(s.start_value)}</td>
      <td className="px-3 py-2 text-right text-stone">{money(s.net_flows)}</td>
      <td className={`px-3 py-2 text-right ${tone(s.gain)}`}>{money(s.gain)}</td>
      <td className={`px-3 py-2 text-right ${tone(s.return_pct)}`}>{pct(s.return_pct)}</td>
      <td className="px-3 py-2 text-right text-stone">
        {s.periods_included}/{s.periods_total}
      </td>
    </tr>
  );
}

export default function ReturnsTab({ snapshot }: { snapshot: string }) {
  const [windowKey, setWindowKey] = useState("ytd");
  const { data, isLoading, isError } = useQuery({
    queryKey: ["returns", windowKey, snapshot],
    queryFn: () => api.getReturns(windowKey, snapshot),
    enabled: !!snapshot,
  });

  if (isLoading) return <p className="text-stone">Calculating returns...</p>;
  if (isError || !data) return <p className="text-coral">Could not load returns for {snapshot}.</p>;

  const h = data.household;
  const chartPoints = data.series.filter(p => p.household !== null);
  const flowsMissing = data.periods.some(p => !p.flows_known);

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3 mb-2">
        <label className="text-sm font-semibold text-stone uppercase tracking-wide">Window</label>
        <select value={windowKey} onChange={e => setWindowKey(e.target.value)}
          className="border border-stone rounded px-3 py-1.5 text-sm text-warm-charcoal bg-white">
          {WINDOWS.map(w => <option key={w.value} value={w.value}>{w.label}</option>)}
        </select>
        {data.start_snapshot && (
          <span className="text-sm text-stone">{data.start_snapshot} to {data.end_snapshot}</span>
        )}
      </div>
      <p className="text-xs text-stone mb-6 max-w-3xl">
        Returns are time-weighted (Modified Dietz between snapshots, chained). They need each snapshot&apos;s
        <code> flows.csv</code> (deposits and withdrawals) so contributions aren&apos;t counted as gains. Where flows
        are missing, only the change in value is shown.
      </p>

      {data.warnings.length > 0 && (
        <div className="mb-6 rounded-lg border border-marigold/50 bg-marigold/10 px-4 py-3 text-sm text-warm-charcoal">
          <ul className="list-disc ml-5">
            {data.warnings.map((w, i) => <li key={i}>{w}</li>)}
          </ul>
        </div>
      )}

      {!h ? (
        <p className="text-stone py-8">Not enough comparable snapshots for this window.</p>
      ) : (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
            <MetricCard label="Return" value={pct(h.return_pct)} accent={h.return_pct !== null && h.return_pct < 0 ? "coral" : "verde"} />
            <MetricCard label="Market gain / loss" value={money(h.gain)} accent={h.gain !== null && h.gain < 0 ? "coral" : "verde"} />
            <MetricCard label="Net contributions" value={money(h.net_flows)} accent="azul" />
            <MetricCard label="Change in value" value={formatCurrency(h.value_change)} accent={h.value_change < 0 ? "coral" : "azul"} />
          </div>

          {h.coverage_complete && h.gain !== null && h.net_flows !== null ? (
            <p className="text-sm text-warm-charcoal mb-8">
              {formatCurrency(h.start_value)} start {h.net_flows >= 0 ? "+" : "−"} {formatCurrency(Math.abs(h.net_flows))} {h.net_flows >= 0 ? "contributed" : "withdrawn"} {h.gain >= 0 ? "+" : "−"} {formatCurrency(Math.abs(h.gain))} market {h.gain >= 0 ? "gain" : "loss"} = <strong>{formatCurrency(h.end_value)}</strong> end
            </p>
          ) : (
            <p className="text-sm text-stone mb-8">
              Start-to-end bridge hidden: {flowsMissing ? "flows are missing for some periods" : "the same accounts are not present in every snapshot"}
              {h.accounts_counted !== undefined && h.accounts_in_latest !== undefined && ` (${h.accounts_counted} accounts counted across periods, ${h.accounts_in_latest} in the latest snapshot)`}.
            </p>
          )}

          {chartPoints.length > 1 && (
            <div className="mb-10">
              <h2 className="font-[Lora,serif] text-xl text-warm-charcoal mb-4">Growth of 100</h2>
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={data.series}>
                  <CartesianGrid stroke="#E8E8E8" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 12 }} />
                  <YAxis domain={["auto", "auto"]} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="household" name="Household" stroke="#1B4965" strokeWidth={2} connectNulls={false} />
                  <Line type="monotone" dataKey="retirement" name="Retirement" stroke="#2D6A4F" strokeWidth={2} connectNulls={false} />
                  <Line type="monotone" dataKey="taxable" name="Taxable" stroke="#E07A5F" strokeWidth={2} connectNulls={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}

          <div className="overflow-x-auto rounded-lg border border-cool-gray">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-cool-white">
                  <th className="text-left px-3 py-3 font-semibold text-stone">Group</th>
                  <th className="text-right px-3 py-3 font-semibold text-stone">Start value</th>
                  <th className="text-right px-3 py-3 font-semibold text-stone">Net contributions</th>
                  <th className="text-right px-3 py-3 font-semibold text-stone">Market gain</th>
                  <th className="text-right px-3 py-3 font-semibold text-stone">Return</th>
                  <th className="text-right px-3 py-3 font-semibold text-stone" title="Periods counted / total periods in the window">Coverage</th>
                </tr>
              </thead>
              <tbody>
                <Row label="Household" s={h} />
                {data.buckets.map(b => <Row key={b.bucket} label={b.bucket} s={b} />)}
                {data.accounts.map(a => (
                  <Row key={a.account} label={a.account_label || a.account} s={a} indent
                    sub={`${[a.institution, a.owner].filter(Boolean).join(" · ")}${a.institution || a.owner ? " · " : ""}${a.account_type}${a.partial ? " · partial" : ""}`} />
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
