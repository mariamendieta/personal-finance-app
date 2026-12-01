"use client";

import { Fragment, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { PositionRow } from "@/lib/api";
import { formatCurrency, formatPercent } from "@/lib/format";
import { buildTree, positionsToCsv } from "@/lib/positions";
import type { Dimension, GroupNode } from "@/lib/positions";
import MetricCard from "@/components/layout/MetricCard";

const GROUPINGS: { label: string; levels: Dimension[] }[] = [
  { label: "Category › Account type › Account", levels: ["position_category", "account_type", "account_label"] },
  { label: "Account › Category", levels: ["account_label", "position_category"] },
  { label: "Owner › Bank › Account › Category", levels: ["owner", "institution", "account", "position_category"] },
  { label: "Retirement vs Taxable › Category", levels: ["tax_bucket", "position_category"] },
  { label: "Account type › Category", levels: ["account_type", "position_category"] },
];

const selectClass = "border border-stone rounded px-3 py-1.5 text-sm text-warm-charcoal bg-white";
const BUCKETS = ["Retirement", "Taxable", "Unknown"];

function gainClass(v: number | null) {
  if (v === null || v === 0) return "text-stone";
  return v > 0 ? "text-verde-hoja" : "text-coral";
}

export default function PositionsTab({ snapshot }: { snapshot: string }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["positions", snapshot],
    queryFn: () => api.getPositions(snapshot),
    enabled: !!snapshot,
  });

  const [view, setView] = useState<"grouped" | "flat">("grouped");
  const [groupingIdx, setGroupingIdx] = useState(0);
  const [bucket, setBucket] = useState("");
  const [accountType, setAccountType] = useState("");
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [sortKey, setSortKey] = useState<keyof PositionRow>("value");
  const [sortDesc, setSortDesc] = useState(true);

  const filtered = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    return data.rows.filter(r =>
      (!bucket || r.tax_bucket === bucket) &&
      (!accountType || r.account_type === accountType) &&
      (!category || r.position_category === category) &&
      (!q || r.ticker.toLowerCase().includes(q) || r.description.toLowerCase().includes(q)));
  }, [data, bucket, accountType, category, search]);

  const total = filtered.reduce((t, r) => t + r.value, 0);
  const totalCost = filtered.reduce((t, r) => t + (r.cost ?? 0), 0);
  const totalGain = filtered.reduce((t, r) => t + (r.unrealized_gl ?? 0), 0);

  const tree = useMemo(() => buildTree(filtered, GROUPINGS[groupingIdx].levels), [filtered, groupingIdx]);

  const sorted = useMemo(() => {
    const dir = sortDesc ? -1 : 1;
    return [...filtered].sort((a, b) => {
      const x = a[sortKey], y = b[sortKey];
      if (x === null || x === undefined) return 1;
      if (y === null || y === undefined) return -1;
      return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y))) * dir;
    });
  }, [filtered, sortKey, sortDesc]);

  if (isLoading) return <p className="text-stone">Loading positions...</p>;
  if (isError || !data) return <p className="text-coral">Could not load positions for {snapshot}.</p>;

  const toggle = (path: string) =>
    setExpanded(prev => {
      const next = new Set(prev);
      next.has(path) ? next.delete(path) : next.add(path);
      return next;
    });

  const download = () => {
    const blob = new Blob([positionsToCsv(sorted)], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `positions_${snapshot}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const q = data.quality;
  const mismatches = (data.reconciliation ?? []).filter(r => r.difference === null || Math.abs(r.difference) > (r.tolerance ?? 0.5));
  const sortBy = (key: keyof PositionRow) => {
    if (key === sortKey) setSortDesc(!sortDesc);
    else { setSortKey(key); setSortDesc(true); }
  };
  const th = (label: string, key: keyof PositionRow, right = false) => (
    <th
      onClick={() => sortBy(key)}
      className={`px-3 py-3 font-semibold text-stone cursor-pointer select-none whitespace-nowrap ${right ? "text-right" : "text-left"}`}
    >
      {label}{key === sortKey ? (sortDesc ? " ↓" : " ↑") : ""}
    </th>
  );

  const renderNode = (node: GroupNode, depth: number): React.ReactNode => {
    const open = expanded.has(node.path);
    return (
      <Fragment key={node.path}>
        <tr onClick={() => toggle(node.path)}
          className={`border-t border-cool-gray cursor-pointer hover:bg-cool-white/60 ${depth === 0 ? "bg-cool-white/40 font-semibold" : ""}`}>
          <td className="px-3 py-2" style={{ paddingLeft: 12 + depth * 22 }}>
            <span className="inline-block w-4 text-stone">{open ? "▾" : "▸"}</span>{node.label}
            <span className="text-stone font-normal text-xs ml-2">{node.count} position{node.count === 1 ? "" : "s"}</span>
          </td>
          <td className="px-3 py-2 text-right">{formatCurrency(node.value)}</td>
          <td className="px-3 py-2 text-right text-stone">{total ? formatPercent(node.value / total * 100) : "—"}</td>
          <td className="px-3 py-2 text-right text-stone">{node.cost ? formatCurrency(node.cost) : "—"}</td>
          <td className={`px-3 py-2 text-right ${gainClass(node.gain)}`}>{node.cost ? formatCurrency(node.gain) : "—"}</td>
        </tr>
        {open && node.children.map(c => renderNode(c, depth + 1))}
        {open && node.rows.map((r, i) => (
          <tr key={`${node.path}/${r.ticker}/${i}`} className="border-t border-cool-gray/60 text-[0.85rem]">
            <td className="px-3 py-1.5" style={{ paddingLeft: 12 + (depth + 1) * 22 + 16 }}>
              <span className="font-medium">{r.ticker || "—"}</span>
              <span className="text-stone ml-2">{r.description}</span>
              {r.position_category === "Unclassified" && <span className="ml-2 text-xs text-marigold">unclassified</span>}
            </td>
            <td className="px-3 py-1.5 text-right">{formatCurrency(r.value)}</td>
            <td className="px-3 py-1.5 text-right text-stone">{total ? formatPercent(r.value / total * 100) : "—"}</td>
            <td className="px-3 py-1.5 text-right text-stone">{r.cost !== null ? formatCurrency(r.cost) : "—"}</td>
            <td className={`px-3 py-1.5 text-right ${gainClass(r.unrealized_gl)}`}>{r.unrealized_gl !== null ? formatCurrency(r.unrealized_gl) : "—"}</td>
          </tr>
        ))}
      </Fragment>
    );
  };

  return (
    <div>
      {data.source === "holdings" && (
        <p className="text-sm text-stone mb-4">
          This snapshot predates <code>positions.csv</code>, so positions come from the older holdings files. Account type may show as Unknown.
        </p>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-6">
        <MetricCard label={`Positions${filtered.length !== data.totals.count ? " (filtered)" : ""}`} value={String(filtered.length)} accent="azul" />
        <MetricCard label="Total value" value={formatCurrency(total)} accent="azul" />
        <MetricCard label="Unrealized gain / loss" value={totalCost ? formatCurrency(totalGain) : "—"} accent={totalGain >= 0 ? "verde" : "coral"} />
      </div>

      {(q.unknown_account_type_value > 0 || q.unclassified_value > 0 || mismatches.length > 0 || data.freshness.length > 0) && (
        <div className="mb-6 rounded-lg border border-marigold/50 bg-marigold/10 px-4 py-3 text-sm text-warm-charcoal">
          <p className="font-semibold mb-1">Data quality</p>
          <ul className="list-disc ml-5">
            {q.unknown_account_type_value > 0 && (
              <li>{formatCurrency(q.unknown_account_type_value)} ({formatPercent(q.unknown_account_type_value / q.total_value * 100)}) is in accounts with an unknown type, so it can&apos;t be tagged Retirement or Taxable.</li>
            )}
            {q.unclassified_value > 0 && (
              <li>{formatCurrency(q.unclassified_value)} ({formatPercent(q.unclassified_value / q.total_value * 100)}) has no position category (asset class unknown), usually because only an account balance was captured.</li>
            )}
            {data.freshness.map(f => (
              <li key={f.account}>{f.account} ({formatCurrency(f.value)}) is as of {f.as_of}, {f.days_old} day{f.days_old === 1 ? "" : "s"} before this snapshot{f.deferred ? ` (${f.note || "skipped on purpose"})` : ""}.</li>
            ))}
            {mismatches.map(m => (
              <li key={m.account}>{m.account}: positions total {formatCurrency(m.positions_total, 2)}{m.balance === null ? " has no matching balance" : ` differs from the balance by ${formatCurrency(m.difference ?? 0, 2)}`}.</li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-3 mb-4">
        <div className="flex rounded overflow-hidden border border-stone text-sm">
          {(["grouped", "flat"] as const).map(v => (
            <button key={v} onClick={() => setView(v)}
              className={`px-3 py-1.5 ${view === v ? "bg-azul text-white" : "bg-white text-stone"}`}>
              {v === "grouped" ? "Grouped" : "All positions"}
            </button>
          ))}
        </div>
        {view === "grouped" && (
          <select value={groupingIdx} onChange={e => { setGroupingIdx(Number(e.target.value)); setExpanded(new Set()); }} className={selectClass}>
            {GROUPINGS.map((g, i) => <option key={g.label} value={i}>{g.label}</option>)}
          </select>
        )}
        <select value={bucket} onChange={e => setBucket(e.target.value)} className={selectClass}>
          <option value="">All buckets</option>
          {BUCKETS.map(b => <option key={b} value={b}>{b}</option>)}
        </select>
        <select value={accountType} onChange={e => setAccountType(e.target.value)} className={selectClass}>
          <option value="">All account types</option>
          {[...data.account_types, "Unknown"].map(t => <option key={t} value={t}>{t}</option>)}
        </select>
        <select value={category} onChange={e => setCategory(e.target.value)} className={selectClass}>
          <option value="">All categories</option>
          {data.categories.map(c => <option key={c} value={c}>{c}</option>)}
        </select>
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search ticker or name"
          className={`${selectClass} w-52`} />
        <button onClick={download} className="ml-auto px-3 py-1.5 text-sm rounded border border-stone text-stone hover:text-azul">
          Download CSV
        </button>
      </div>

      {filtered.length === 0 ? (
        <p className="text-stone py-8">No positions match these filters.</p>
      ) : view === "grouped" ? (
        <div className="overflow-x-auto rounded-lg border border-cool-gray">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-cool-white">
                <th className="text-left px-3 py-3 font-semibold text-stone">
                  {GROUPINGS[groupingIdx].label} <span className="font-normal">(click to expand)</span>
                </th>
                <th className="text-right px-3 py-3 font-semibold text-stone">Value</th>
                <th className="text-right px-3 py-3 font-semibold text-stone">% of total</th>
                <th className="text-right px-3 py-3 font-semibold text-stone">Cost</th>
                <th className="text-right px-3 py-3 font-semibold text-stone">Gain / loss</th>
              </tr>
            </thead>
            <tbody>{tree.map(n => renderNode(n, 0))}</tbody>
            <tfoot>
              <tr className="border-t-2 border-warm-charcoal bg-cool-white font-semibold">
                <td className="px-3 py-2.5">Total</td>
                <td className="px-3 py-2.5 text-right">{formatCurrency(total)}</td>
                <td className="px-3 py-2.5 text-right">100%</td>
                <td className="px-3 py-2.5 text-right">{totalCost ? formatCurrency(totalCost) : "—"}</td>
                <td className={`px-3 py-2.5 text-right ${gainClass(totalGain)}`}>{totalCost ? formatCurrency(totalGain) : "—"}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-cool-gray">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-cool-white">
                {th("Bank", "institution")}
                {th("Account", "account")}
                {th("Owner", "owner")}
                {th("Type", "account_type")}
                {th("Bucket", "tax_bucket")}
                {th("Category", "position_category")}
                {th("Ticker", "ticker")}
                {th("Description", "description")}
                {th("Quantity", "quantity", true)}
                {th("Price", "price", true)}
                {th("Value", "value", true)}
                {th("Cost", "cost", true)}
                {th("Gain / loss", "unrealized_gl", true)}
              </tr>
            </thead>
            <tbody>
              {sorted.map((r, i) => (
                <tr key={`${r.account}/${r.ticker}/${i}`} className="border-t border-cool-gray">
                  <td className="px-3 py-1.5 whitespace-nowrap">{r.institution || "—"}</td>
                  <td className="px-3 py-1.5 whitespace-nowrap">{r.account}{r.last4 ? <span className="text-stone text-xs ml-1">…{r.last4}</span> : null}</td>
                  <td className="px-3 py-1.5 whitespace-nowrap">{r.owner || "—"}</td>
                  <td className="px-3 py-1.5 whitespace-nowrap">{r.account_type}</td>
                  <td className="px-3 py-1.5">{r.tax_bucket}</td>
                  <td className="px-3 py-1.5 whitespace-nowrap">{r.position_category}</td>
                  <td className="px-3 py-1.5 font-medium">{r.ticker || "—"}</td>
                  <td className="px-3 py-1.5 text-stone max-w-[18rem] truncate" title={r.description}>{r.description}</td>
                  <td className="px-3 py-1.5 text-right">{r.quantity !== null ? r.quantity.toLocaleString("en-US", { maximumFractionDigits: 3 }) : "—"}</td>
                  <td className="px-3 py-1.5 text-right">{r.price !== null ? formatCurrency(r.price, 2) : "—"}</td>
                  <td className="px-3 py-1.5 text-right">{formatCurrency(r.value, 2)}</td>
                  <td className="px-3 py-1.5 text-right text-stone">{r.cost !== null ? formatCurrency(r.cost, 2) : "—"}</td>
                  <td className={`px-3 py-1.5 text-right ${gainClass(r.unrealized_gl)}`}>{r.unrealized_gl !== null ? formatCurrency(r.unrealized_gl, 2) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
