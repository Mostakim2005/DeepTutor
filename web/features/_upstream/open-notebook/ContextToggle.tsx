"use client";

import type React from "react";
import { EyeOff, FileText, Lightbulb } from "lucide-react";

import Button from "@/shared/ui/Button";
import { cn } from "@/shared/ui/styles";
import Tooltip from "@/shared/ui/Tooltip";

import type { ContextMode } from "./source-context";

export interface ContextToggleProps<TMode extends ContextMode = ContextMode> {
  mode: TMode;
  hasInsights?: boolean;
  onChange: (mode: TMode) => void;
  className?: string;
  labels?: Partial<Record<ContextMode, string>>;
}

const DEFAULT_LABELS: Record<ContextMode, string> = {
  off: "Off — excluded from chat context",
  insights: "Summary Only — inject insight cards",
  full: "Full Content — inject complete source",
};

const MODE_STYLE = {
  off: {
    icon: EyeOff,
    color: "text-slate-400 dark:text-slate-500",
    bgColor: "hover:bg-slate-100 dark:hover:bg-slate-800",
  },
  insights: {
    icon: Lightbulb,
    color: "text-amber-600 dark:text-amber-400",
    bgColor: "hover:bg-amber-50 dark:hover:bg-amber-950/40",
  },
  full: {
    icon: FileText,
    color: "text-emerald-600 dark:text-emerald-400",
    bgColor: "hover:bg-emerald-50 dark:hover:bg-emerald-950/40",
  },
} as const;

export function ContextToggle<TMode extends ContextMode = ContextMode>({
  mode,
  hasInsights = false,
  onChange,
  className,
  labels,
}: ContextToggleProps<TMode>) {
  const style = MODE_STYLE[mode];
  const Icon = style.icon;
  const label = labels?.[mode] ?? DEFAULT_LABELS[mode];

  const availableModes = (
    hasInsights ? ["off", "insights", "full"] : ["off", "full"]
  ) as TMode[];

  const handleClick = (e: React.MouseEvent<HTMLButtonElement>) => {
    e.stopPropagation();
    const currentIndex = availableModes.indexOf(mode);
    const nextIndex = (currentIndex + 1) % availableModes.length;
    onChange(availableModes[nextIndex]);
  };

  return (
    <Tooltip content={`${label} (click to cycle)`}>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        aria-label={label}
        data-context-mode={mode}
        className={cn("h-8 w-8 p-0 transition-colors", style.bgColor, className)}
        onClick={handleClick}
      >
        <Icon className={cn("h-4 w-4", style.color)} />
      </Button>
    </Tooltip>
  );
}
