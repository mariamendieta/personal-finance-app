"use client";

import { useMemo, useState } from "react";
import { api, TargetError } from "@/lib/api";
import type { TargetConfig } from "@/lib/api";

interface Row { cat: string; group: string; excluded: boolean }

const input = "border border-stone rounded px-2 py-1 text-sm text-warm-charcoal bg-white";

export default function TargetEditor({
  categories, existing, onDone, onCancel,
}: {
  categories: string[];
  existing: TargetConfig | null;
  onDone: () => void;
  onCancel: () => void;
}) {
  const [rows, setRows] = useState<Row[]>(() => {
    const catToGroup: Record<string, string> = {};
    for (const [g, cats] of Object.entries(existing?.groups ?? {})) for (const c of cats) catToGroup[c] = g;
    return categories.map(cat => ({ cat, group: catToGroup[cat] ?? cat, excluded: existing?.exclude?.includes(cat) ?? false }));
  });
  const [targets, setTargets] = useState<Record<string, string>>(
    () => Object.fromEntries(Object.entries(existing?.targets ?? {}).map(([k, v]) => [k, String(v)])),
  );
  const [band, setBand] = useState(String(existing?.band_points ?? 5));
  const [asOf, setAsOf] = useState(existing?.as_of ?? new Date().toISOString().slice(0, 10));
  const [source, setSource] = useState(existing?.source ?? "");
  const [errors, setErrors] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [confirm, setConfirm] = useState<"save" | "remove" | null>(null);

  const groupNames = useMemo(() => {
    const seen: string[] = [];
    for (const r of rows) if (!r.excluded && r.group.trim() && !seen.includes(r.group.trim())) seen.push(r.group.trim());
    return seen;
  }, [rows]);

  const total = groupNames.reduce((t, g) => t + (parseFloat(targets[g] ?? "") || 0), 0);
  const totalOk = Math.abs(total - 100) < 0.01;

  const setRow = (cat: string, patch: Partial<Row>) => setRows(rs => rs.map(r => (r.cat === cat ? { ...r, ...patch } : r)));

  const payload = (): TargetConfig => {
    const byGroup: Record<string, string[]> = {};
    for (const r of rows) if (!r.excluded) (byGroup[r.group.trim()] ??= []).push(r.cat);
    const groups: Record<string, string[]> = {};
    for (const [g, cats] of Object.entries(byGroup)) if (!(cats.length === 1 && cats[0] === g)) groups[g] = cats;
    const t: Record<string, number> = {};
    for (const g of groupNames) if ((targets[g] ?? "").trim() !== "") t[g] = parseFloat(targets[g]);
    return { as_of: asOf, source, band_points: parseFloat(band) || 0, exclude: rows.filter(r => r.excluded).map(r => r.cat), groups, targets: t };
  };

  const save = async () => {
    setSaving(true); setErrors([]);
    try {
      await api.saveTarget(payload());
      onDone();
    } catch (e) {
      setErrors(e instanceof TargetError ? e.messages : ["Could not save the target."]);
      setConfirm(null);
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    setSaving(true);
    try { await api.deleteTarget(); onDone(); } catch { setErrors(["Could not remove the target."]); setConfirm(null); }
    finally { setSaving(false); }
  };

  return (
    <div className="rounded-lg border border-cool-gray bg-cool-white/50 p-5 mb-6">
      <h3 className="font-semibold text-warm-charcoal mb-1">{existing ? "Edit target" : "Set a target"}</h3>
      <p className="text-sm text-stone mb-4">
        Step 1: put each category in a group (the default is its own), or leave it out of the percentages.
        Step 2: enter a target for each group. This only records what you decide; it does not suggest numbers.
      </p>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        <div>
          <p className="text-xs font-semibold text-stone uppercase tracking-wide mb-2">1. Groups</p>
          <table className="w-full text-sm">
            <thead><tr className="text-left text-stone"><th className="py-1 font-medium">Category</th><th className="py-1 font-medium">Group</th><th className="py-1 font-medium">Leave out</th></tr></thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.cat} className="border-t border-cool-gray">
                  <td className="py-1.5 pr-2">{r.cat}</td>
                  <td className="py-1.5 pr-2">
                    <input className={`${input} w-40 ${r.excluded ? "opacity-40" : ""}`} value={r.group} disabled={r.excluded}
                      onChange={e => setRow(r.cat, { group: e.target.value })} />
                  </td>
                  <td className="py-1.5"><input type="checkbox" checked={r.excluded} onChange={e => setRow(r.cat, { excluded: e.target.checked })} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div>
          <p className="text-xs font-semibold text-stone uppercase tracking-wide mb-2">2. Targets</p>
          <table className="w-full text-sm mb-2">
            <tbody>
              {groupNames.map(g => (
                <tr key={g} className="border-t border-cool-gray">
                  <td className="py-1.5 pr-2">{g}</td>
                  <td className="py-1.5 text-right">
                    <input className={`${input} w-20 text-right`} inputMode="decimal" value={targets[g] ?? ""} placeholder="%"
                      onChange={e => setTargets(t => ({ ...t, [g]: e.target.value }))} /> %
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className={`text-sm mb-4 ${totalOk ? "text-verde-hoja" : "text-coral"}`}>Total {total.toFixed(1)}%{totalOk ? "" : " (must be 100%)"}</p>

          <div className="grid grid-cols-2 gap-3 text-sm">
            <label className="flex flex-col gap-1 text-stone">Date agreed
              <input type="date" className={input} value={asOf} onChange={e => setAsOf(e.target.value)} /></label>
            <label className="flex flex-col gap-1 text-stone">On target within (± points)
              <input className={input} inputMode="decimal" value={band} onChange={e => setBand(e.target.value)} /></label>
            <label className="flex flex-col gap-1 text-stone col-span-2">Who agreed it, and where it is written down
              <input className={input} value={source} placeholder="e.g. decided with our advisor; notes in …" onChange={e => setSource(e.target.value)} /></label>
          </div>
        </div>
      </div>

      {errors.length > 0 && (
        <ul className="list-disc ml-5 mt-4 text-sm text-coral">{errors.map((m, i) => <li key={i}>{m}</li>)}</ul>
      )}

      <div className="flex flex-wrap items-center gap-3 mt-5">
        {confirm === "save" ? (
          <>
            <span className="text-sm text-warm-charcoal">This replaces the target recorded on {existing?.as_of}.</span>
            <button onClick={save} disabled={saving} className="px-3 py-1.5 text-sm rounded bg-azul text-white">Confirm replace</button>
            <button onClick={() => setConfirm(null)} className="px-3 py-1.5 text-sm rounded border border-stone text-stone">Back</button>
          </>
        ) : confirm === "remove" ? (
          <>
            <span className="text-sm text-warm-charcoal">Remove the target? Drift will no longer be measured.</span>
            <button onClick={remove} disabled={saving} className="px-3 py-1.5 text-sm rounded bg-coral text-white">Confirm remove</button>
            <button onClick={() => setConfirm(null)} className="px-3 py-1.5 text-sm rounded border border-stone text-stone">Back</button>
          </>
        ) : (
          <>
            <button onClick={() => (existing ? setConfirm("save") : save())} disabled={saving || !totalOk || !source.trim()}
              className="px-3 py-1.5 text-sm rounded bg-azul text-white disabled:opacity-40">Save target</button>
            <button onClick={onCancel} className="px-3 py-1.5 text-sm rounded border border-stone text-stone">Cancel</button>
            {existing && <button onClick={() => setConfirm("remove")} className="ml-auto px-3 py-1.5 text-sm rounded border border-coral text-coral">Remove target</button>}
          </>
        )}
      </div>
    </div>
  );
}
