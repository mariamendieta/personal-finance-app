"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { formatCurrency, formatPercent } from "@/lib/format";
import TargetEditor from "@/components/investments/TargetEditor";

const STATUS_STYLE: Record<string, string> = {
  "within band": "text-verde-hoja",
  over: "text-coral",
  under: "text-coral",
  "no target": "text-stone",
};

export default function AllocationDrift({ snapshot }: { snapshot: string }) {
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: ["drift", snapshot],
    queryFn: () => api.getDrift(snapshot),
    enabled: !!snapshot,
  });
  const { data: target } = useQuery({ queryKey: ["target"], queryFn: api.getTarget });
  const [editing, setEditing] = useState(false);
  if (!data) return null;

  const editor = editing && target ? (
    <TargetEditor
      categories={target.categories}
      existing={target.config}
      onCancel={() => setEditing(false)}
      onDone={() => {
        setEditing(false);
        queryClient.invalidateQueries({ queryKey: ["drift"] });
        queryClient.invalidateQueries({ queryKey: ["target"] });
      }}
    />
  ) : null;

  if (!data.configured) {
    return (
      <div>
        <h2 className="font-[Lora,serif] text-xl text-warm-charcoal mb-1">Allocation vs Target</h2>
        <p className="text-sm text-stone mb-3">
          No target mix is set, so there is nothing to measure drift against. The targets are your household&apos;s own decision
          (set with your advisor); this page only compares the portfolio to whatever you record.
        </p>
        {editor ?? (
          <button onClick={() => setEditing(true)} className="px-3 py-1.5 text-sm rounded bg-azul text-white">Set a target</button>
        )}
      </div>
    );
  }

  const rows = data.rows ?? [];
  const types = data.account_types ?? [];
  return (
    <div>
      <div className="flex items-center gap-3 mb-1">
        <h2 className="font-[Lora,serif] text-xl text-warm-charcoal">Allocation vs Target</h2>
        {!editing && <button onClick={() => setEditing(true)} className="px-3 py-1 text-xs rounded border border-stone text-stone hover:text-azul">Edit target</button>}
      </div>
      {editor}
      <p className="text-sm text-stone mb-4">
        Target set {data.as_of ?? "(undated)"}{data.source ? ` · ${data.source}` : ""}. Within ±{data.band_points} points counts as on target
        {data.excluded && data.excluded.length > 0 ? `; ${data.excluded.join(", ")} left out of the percentages` : ""}.
      </p>
      {data.warnings && data.warnings.length > 0 && (
        <div className="mb-4 rounded-lg border border-marigold/50 bg-marigold/10 px-4 py-3 text-sm text-warm-charcoal">
          <ul className="list-disc ml-5">{data.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
        </div>
      )}
      <div className="overflow-x-auto rounded-lg border border-cool-gray">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-cool-white">
              <th className="text-left px-4 py-3 font-semibold text-stone">Group</th>
              <th className="text-right px-4 py-3 font-semibold text-stone">Value</th>
              {types.map(t => <th key={t} className="text-right px-4 py-3 font-semibold text-stone">{t}</th>)}
              <th className="text-right px-4 py-3 font-semibold text-stone">Current</th>
              <th className="text-right px-4 py-3 font-semibold text-stone">Target</th>
              <th className="text-right px-4 py-3 font-semibold text-stone">Difference</th>
              <th className="text-right px-4 py-3 font-semibold text-stone">vs target in $</th>
              <th className="text-left px-4 py-3 font-semibold text-stone">Status</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.group} className="border-t border-cool-gray">
                <td className="px-4 py-2.5 font-medium">{r.group}</td>
                <td className="px-4 py-2.5 text-right">{formatCurrency(r.value)}</td>
                {types.map(t => (
                  <td key={t} className="px-4 py-2.5 text-right text-stone">
                    {Math.abs(r.by_account_type?.[t] ?? 0) >= 0.5 ? formatCurrency(r.by_account_type![t]) : "—"}
                  </td>
                ))}
                <td className="px-4 py-2.5 text-right">{formatPercent(r.pct)}</td>
                <td className="px-4 py-2.5 text-right text-stone">{r.target_pct === null ? "—" : formatPercent(r.target_pct)}</td>
                <td className="px-4 py-2.5 text-right">
                  {r.drift_points === null ? "—" : `${r.drift_points >= 0 ? "+" : ""}${r.drift_points.toFixed(1)} pts`}
                </td>
                <td className="px-4 py-2.5 text-right text-stone">
                  {r.value_vs_target === null ? "—" : `${r.value_vs_target >= 0 ? "+" : "−"}${formatCurrency(Math.abs(r.value_vs_target))}`}
                </td>
                <td className={`px-4 py-2.5 ${STATUS_STYLE[r.status]}`}>{r.status}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="border-t-2 border-warm-charcoal bg-cool-white font-semibold">
              <td className="px-4 py-2.5">Total measured</td>
              <td className="px-4 py-2.5 text-right">{formatCurrency(data.total ?? 0)}</td>
              {types.map(t => (
                <td key={t} className="px-4 py-2.5 text-right">{formatCurrency(data.totals_by_account_type?.[t] ?? 0)}</td>
              ))}
              <td colSpan={5} />
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  );
}
