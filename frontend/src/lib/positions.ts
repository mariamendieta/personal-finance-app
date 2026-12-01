import type { PositionRow } from "@/lib/api";

export type Dimension = "position_category" | "account_type" | "account" | "account_label" | "owner" | "institution" | "tax_bucket";

export interface GroupNode {
  path: string; // unique id: parent path + this label
  label: string;
  value: number;
  cost: number;
  gain: number;
  count: number;
  children: GroupNode[]; // empty at the last level, where `rows` holds the positions
  rows: PositionRow[];
}

/** Group positions into a tree, one level per dimension. */
export function buildTree(rows: PositionRow[], levels: Dimension[], parent = ""): GroupNode[] {
  if (levels.length === 0) return [];
  const [dim, ...rest] = levels;
  const groups = new Map<string, PositionRow[]>();
  for (const r of rows) {
    const k = r[dim] || "Unknown";
    const list = groups.get(k);
    if (list) list.push(r);
    else groups.set(k, [r]);
  }
  const nodes: GroupNode[] = [];
  for (const [label, members] of groups) {
    const path = `${parent}/${label}`;
    nodes.push({
      path,
      label,
      value: sum(members, "value"),
      cost: sum(members, "cost"),
      gain: sum(members, "unrealized_gl"),
      count: members.length,
      children: buildTree(members, rest, path),
      rows: rest.length === 0 ? [...members].sort((a, b) => b.value - a.value) : [],
    });
  }
  return nodes.sort((a, b) => b.value - a.value);
}

function sum(rows: PositionRow[], key: "value" | "cost" | "unrealized_gl"): number {
  return rows.reduce((t, r) => t + (r[key] ?? 0), 0);
}

function csvCell(v: unknown): string {
  const s = v === null || v === undefined ? "" : String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function positionsToCsv(rows: PositionRow[]): string {
  const cols: (keyof PositionRow)[] = [
    "institution", "account", "last4", "owner", "account_type", "tax_bucket", "position_category", "asset_class",
    "ticker", "description", "quantity", "price", "value", "cost", "unrealized_gl",
  ];
  return [cols.join(","), ...rows.map(r => cols.map(c => csvCell(r[c])).join(","))].join("\n");
}
