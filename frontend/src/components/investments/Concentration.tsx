"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { formatCurrency, formatPercent } from "@/lib/format";

export default function Concentration({ snapshot }: { snapshot: string }) {
  const { data } = useQuery({
    queryKey: ["concentration", snapshot],
    queryFn: () => api.getConcentration(snapshot, 10),
    enabled: !!snapshot,
  });
  if (!data || data.items.length === 0) return null;
  const max = Math.max(...data.items.map(i => i.pct_of_total));

  return (
    <div>
      <h2 className="font-[Lora,serif] text-xl text-warm-charcoal mb-1">Largest Holdings</h2>
      <p className="text-sm text-stone mb-4">
        The top {data.items.length} holdings are {formatPercent(data.top_pct)} of the portfolio. Each ticker is counted
        across all accounts; funds that track the same index (for example several S&amp;P 500 funds) are not combined.
      </p>
      <div className="overflow-x-auto rounded-lg border border-cool-gray">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-cool-white">
              <th className="text-left px-4 py-3 font-semibold text-stone">Holding</th>
              <th className="text-left px-4 py-3 font-semibold text-stone">Category</th>
              <th className="text-right px-4 py-3 font-semibold text-stone">Accounts</th>
              <th className="text-right px-4 py-3 font-semibold text-stone">Value</th>
              <th className="px-4 py-3 font-semibold text-stone text-left w-1/4">% of portfolio</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map(i => (
              <tr key={i.ticker} className="border-t border-cool-gray">
                <td className="px-4 py-2.5">
                  <span className="font-medium">{i.ticker}</span>
                  <span className="text-stone ml-2 text-xs">{i.description}</span>
                </td>
                <td className="px-4 py-2.5 text-stone">{i.category}</td>
                <td className="px-4 py-2.5 text-right text-stone">{i.accounts}</td>
                <td className="px-4 py-2.5 text-right">{formatCurrency(i.value)}</td>
                <td className="px-4 py-2.5">
                  <div className="flex items-center gap-2">
                    <div className="h-2 rounded bg-azul" style={{ width: `${(i.pct_of_total / max) * 100}%`, minWidth: 2 }} />
                    <span className="text-stone text-xs whitespace-nowrap">{formatPercent(i.pct_of_total)}</span>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
