"use client";

import { useId, useMemo } from "react";

import {
  computePlanLayout,
  type PlanEdge,
  type PlanNode,
  type PlanNodeStatus,
} from "./plan-core";

export const ARROW_HEAD =
  "M48,55.2C49.4,54.6 50.2,53.4 50.2,52C50.2,50.6 49.4,49.4 48,48.8C38.2,45.6 29.2,38.8 21,28.4C15.2,21.4 11.4,13.2 9.6,3.8C9,1.2 7.4,0 4.8,0C1.6,0 0,1.6 0,5L0.2,5.6C3.6,23 12.6,36.8 27.2,47.2L27.2,56.8C12.6,67.2 3.6,81 0.2,98.4L0,99C0,102.4 1.6,104 4.8,104C7.4,104 9,102.8 9.6,100.2C11.4,90.8 15.2,82.6 21,75.6C29.2,65.2 38.2,58.4 48,55.2Z";

const STATUS_STYLE: Record<
  PlanNodeStatus,
  { rectClass: string; textClass: string }
> = {
  current: {
    rectClass:
      "fill-amber-50 stroke-amber-500 dark:fill-amber-950/60 dark:stroke-amber-400",
    textClass: "fill-slate-900 font-semibold dark:fill-amber-100",
  },
  visited: {
    rectClass:
      "fill-emerald-50 stroke-emerald-600 dark:fill-emerald-950/50 dark:stroke-emerald-400",
    textClass: "fill-slate-900 font-medium dark:fill-emerald-100",
  },
  upcoming: {
    rectClass: "fill-slate-50 stroke-slate-300 dark:fill-slate-900 dark:stroke-slate-700",
    textClass: "fill-slate-500 dark:fill-slate-400",
  },
};

export interface PlanDagCanvasProps {
  nodes: ReadonlyArray<PlanNode & { status?: PlanNodeStatus }>;
  edges: ReadonlyArray<PlanEdge>;
  onNodeClick?: (nodeId: string) => void;
}

export function PlanDagCanvas({
  nodes,
  edges,
  onNodeClick,
}: PlanDagCanvasProps) {
  const markerId = useId().replace(/[^a-zA-Z0-9-]/g, "");
  const layout = useMemo(() => computePlanLayout(nodes, edges), [nodes, edges]);
  const statusById = useMemo(
    () =>
      new Map<string, PlanNodeStatus>(
        nodes.map((n) => [n.id, n.status ?? "upcoming"]),
      ),
    [nodes],
  );

  if (nodes.length === 0) {
    return (
      <div className="flex h-32 items-center justify-center rounded-lg border border-dashed border-slate-300 text-xs text-slate-500 dark:border-slate-700 dark:text-slate-400">
        No prerequisite DAG planned yet.
      </div>
    );
  }

  return (
    <svg
      viewBox={`0 0 ${layout.width} ${layout.height}`}
      className="block h-auto w-full"
      role="img"
      aria-label="Diagnostic prerequisite DAG"
    >
      <defs>
        <marker
          id={markerId}
          viewBox="0 0 50.2 104"
          refX={27.2}
          refY={52}
          markerWidth={8}
          markerHeight={10}
          markerUnits="userSpaceOnUse"
          orient="auto"
        >
          <path d={ARROW_HEAD} className="fill-slate-600 dark:fill-slate-300" />
        </marker>
      </defs>

      {layout.edges.map((edge) => (
        <path
          key={`${edge.from}->${edge.to}`}
          d={edge.path}
          fill="none"
          className="stroke-slate-400 dark:stroke-slate-600"
          strokeWidth={1.25}
          markerEnd={`url(#${markerId})`}
        />
      ))}

      {layout.nodes.map((node) => {
        const status = statusById.get(node.id) ?? "upcoming";
        const style = STATUS_STYLE[status];
        return (
          <g
            key={node.id}
            transform={`translate(${node.x}, ${node.y})`}
            data-testid={`plan-node-${node.id}`}
            data-status={status}
            onClick={() => onNodeClick?.(node.id)}
            className={onNodeClick ? "cursor-pointer" : undefined}
          >
            <rect
              width={node.width}
              height={node.height}
              rx={4}
              strokeWidth={1.25}
              className={style.rectClass}
            />
            <text
              x={node.width / 2}
              y={node.height / 2}
              textAnchor="middle"
              dominantBaseline="central"
              className={`text-xs ${style.textClass}`}
            >
              {node.title.length > 24 ? `${node.title.slice(0, 22)}...` : node.title}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
