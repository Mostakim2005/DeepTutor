export type PlanNodeStatus = "current" | "visited" | "upcoming";

export interface PlanNode {
  id: string;
  title: string;
  summary?: string;
}

export interface PlanEdge {
  from: string;
  to: string;
}

export interface PlanTree {
  nodes: ReadonlyArray<PlanNode>;
  edges: ReadonlyArray<PlanEdge>;
  version?: number;
}

export interface DerivedPlanStatuses {
  current: string | null;
  visited: Set<string>;
}

export function derivePlanStatuses(
  tree: PlanTree,
  events: ReadonlyArray<string | { nodeId?: string; node_id?: string }>,
): DerivedPlanStatuses {
  const valid = new Set(tree.nodes.map((n) => n.id));
  const runs: string[] = [];
  for (const ev of events) {
    const id = typeof ev === "string" ? ev : (ev.nodeId ?? ev.node_id ?? "");
    if (!id || !valid.has(id)) continue;
    if (runs.length === 0 || runs[runs.length - 1] !== id) {
      runs.push(id);
    }
  }
  const current = runs.length > 0 ? runs[runs.length - 1]! : null;
  const visited = new Set(runs.slice(0, -1));
  return { current, visited };
}

export function derivedNodeStatus(
  statuses: DerivedPlanStatuses,
  nodeId: string,
): PlanNodeStatus {
  if (statuses.current === nodeId) return "current";
  if (statuses.visited.has(nodeId)) return "visited";
  return "upcoming";
}

export interface PositionedPlanNode extends PlanNode {
  x: number;
  y: number;
  width: number;
  height: number;
  depth: number;
}

export interface PositionedPlanLayout {
  nodes: PositionedPlanNode[];
  edges: Array<{ from: string; to: string; path: string }>;
  width: number;
  height: number;
}

export function topoFor(
  nodes: ReadonlyArray<PlanNode>,
  edges: ReadonlyArray<PlanEdge>,
): { order: PlanNode[]; depth: Map<string, number> } {
  const index = new Map(nodes.map((n, i) => [n.id, i] as const));
  const indegree = new Map<string, number>(nodes.map((n) => [n.id, 0] as const));
  const dependents = new Map<string, string[]>();
  for (const e of edges) {
    if (!index.has(e.from) || !index.has(e.to)) continue;
    indegree.set(e.to, (indegree.get(e.to) ?? 0) + 1);
    const list = dependents.get(e.from);
    if (list) list.push(e.to);
    else dependents.set(e.from, [e.to]);
  }
  const ready = nodes
    .filter((n) => (indegree.get(n.id) ?? 0) === 0)
    .map((n) => n.id);
  const order: PlanNode[] = [];
  const depth = new Map<string, number>();
  const byId = new Map(nodes.map((n) => [n.id, n] as const));
  while (ready.length > 0) {
    ready.sort((a, b) => (index.get(a) ?? 0) - (index.get(b) ?? 0));
    const id = ready.shift()!;
    const node = byId.get(id);
    if (node) order.push(node);
    const d = depth.get(id) ?? 0;
    depth.set(id, d);
    for (const t of dependents.get(id) ?? []) {
      if ((depth.get(t) ?? -1) < d + 1) depth.set(t, d + 1);
      const left = (indegree.get(t) ?? 0) - 1;
      indegree.set(t, left);
      if (left === 0) ready.push(t);
    }
  }
  for (const n of nodes) {
    if (!depth.has(n.id)) {
      order.push(n);
      depth.set(n.id, 0);
    }
  }
  return { order, depth };
}

export function computePlanLayout(
  nodes: ReadonlyArray<PlanNode>,
  edges: ReadonlyArray<PlanEdge>,
): PositionedPlanLayout {
  if (nodes.length === 0) {
    return { nodes: [], edges: [], width: 1, height: 1 };
  }
  const { order, depth } = topoFor(nodes, edges);
  const byDepth = new Map<number, PlanNode[]>();
  for (const node of order) {
    const d = depth.get(node.id) ?? 0;
    const row = byDepth.get(d);
    if (row) row.push(node);
    else byDepth.set(d, [node]);
  }

  const NODE_W = 168;
  const NODE_H = 48;
  const GAP_X = 28;
  const GAP_Y = 56;
  const PAD = 16;

  const depths = [...byDepth.keys()].sort((a, b) => a - b);
  const maxCols = Math.max(1, ...depths.map((d) => byDepth.get(d)?.length ?? 1));
  const totalWidth = Math.max(240, maxCols * NODE_W + (maxCols - 1) * GAP_X + 2 * PAD);

  const posById = new Map<string, PositionedPlanNode>();
  const positioned: PositionedPlanNode[] = [];
  for (const d of depths) {
    const row = byDepth.get(d) ?? [];
    const rowW = row.length * NODE_W + Math.max(0, row.length - 1) * GAP_X;
    const startX = (totalWidth - rowW) / 2;
    const y = PAD + d * (NODE_H + GAP_Y);
    row.forEach((node, col) => {
      const item: PositionedPlanNode = {
        ...node,
        x: startX + col * (NODE_W + GAP_X),
        y,
        width: NODE_W,
        height: NODE_H,
        depth: d,
      };
      posById.set(node.id, item);
      positioned.push(item);
    });
  }

  const positionedEdges = edges
    .map((e) => {
      const src = posById.get(e.from);
      const dst = posById.get(e.to);
      if (!src || !dst) return null;
      const sx = src.x + src.width / 2;
      const sy = src.y + src.height;
      const tx = dst.x + dst.width / 2;
      const ty = dst.y - 4;
      const midY = (sy + ty) / 2;
      return {
        from: e.from,
        to: e.to,
        path: `M ${sx} ${sy} C ${sx} ${midY}, ${tx} ${midY}, ${tx} ${ty}`,
      };
    })
    .filter((item): item is { from: string; to: string; path: string } => item !== null);

  const totalHeight =
    PAD * 2 + depths.length * NODE_H + Math.max(0, depths.length - 1) * GAP_Y;
  return {
    nodes: positioned,
    edges: positionedEdges,
    width: totalWidth,
    height: totalHeight,
  };
}
