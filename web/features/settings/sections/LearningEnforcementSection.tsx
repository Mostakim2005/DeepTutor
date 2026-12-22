"use client";

import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";

import { apiFetch } from "@/shared/api/client";

export type EnforcementLevelId =
  | "level_0_reference"
  | "level_1_assisted_socratic"
  | "level_2_mastery_gated"
  | "level_3_strict_exam";

export interface EnforcementFlags {
  frontier_prerequisite_lock: boolean;
  attempt_first_ui_lock: boolean;
  worked_faded_cold_ladder: boolean;
  sandbox_stem_verification: boolean;
  personal_kg_3q_promotion_gate: boolean;
  hints_enabled: boolean;
  fresh_surface_retest: boolean;
}

export interface EnforcementPolicy {
  level: EnforcementLevelId;
  label: string;
  description: string;
  overrides: Partial<EnforcementFlags>;
  effective: EnforcementFlags;
  presets: Record<
    EnforcementLevelId,
    { label: string; description: string; flags: EnforcementFlags }
  >;
}

const FLAG_LABELS: ReadonlyArray<{ key: keyof EnforcementFlags; label: string }> =
  [
    { key: "frontier_prerequisite_lock", label: "Frontier prerequisite lock" },
    { key: "attempt_first_ui_lock", label: "Attempt-first solution lock" },
    { key: "worked_faded_cold_ladder", label: "Worked → Faded → Cold ladder" },
    { key: "sandbox_stem_verification", label: "Sandbox STEM verification gate" },
    {
      key: "personal_kg_3q_promotion_gate",
      label: "3-question personal KG promotion gate",
    },
    { key: "hints_enabled", label: "Hints enabled before attempt" },
    { key: "fresh_surface_retest", label: "Fresh-surface retest of misses" },
  ];

const LEVEL_ORDER: readonly EnforcementLevelId[] = [
  "level_0_reference",
  "level_1_assisted_socratic",
  "level_2_mastery_gated",
  "level_3_strict_exam",
];

export function LearningEnforcementSection() {
  const [policy, setPolicy] = useState<EnforcementPolicy | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void apiFetch("/api/settings/learning-enforcement", { method: "GET" })
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = (await res.json()) as EnforcementPolicy;
        if (active) setPolicy(data);
      })
      .catch((err: unknown) => {
        if (active) {
          setError(err instanceof Error ? err.message : String(err));
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const persist = async (
    level: EnforcementLevelId,
    overrides: Partial<EnforcementFlags>,
  ) => {
    setSaving(true);
    setError(null);
    try {
      const res = await apiFetch("/api/settings/learning-enforcement", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ level, overrides }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const next = (await res.json()) as EnforcementPolicy;
      setPolicy(next);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  if (!policy) {
    return (
      <section className="rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-600 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
        {error
          ? `Failed to load enforcement settings: ${error}`
          : "Loading learning enforcement…"}
      </section>
    );
  }

  return (
    <section
      className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900"
      aria-labelledby="learning-enforcement-heading"
    >
      <div className="flex items-center gap-2">
        <ShieldCheck className="h-4 w-4 text-teal-600" aria-hidden="true" />
        <h2
          id="learning-enforcement-heading"
          className="text-base font-semibold text-slate-900 dark:text-slate-100"
        >
          Learning Enforcement Level
        </h2>
      </div>

      <div
        role="radiogroup"
        aria-label="Active learning enforcement preset"
        className="grid gap-2 sm:grid-cols-2"
      >
        {LEVEL_ORDER.map((levelId) => {
          const preset = policy.presets[levelId];
          if (!preset) return null;
          const selected = policy.level === levelId;
          return (
            <button
              key={levelId}
              type="button"
              role="radio"
              aria-checked={selected}
              disabled={saving}
              onClick={() => void persist(levelId, {})}
              className={
                selected
                  ? "rounded-lg border border-teal-600 bg-teal-50 p-3 text-left text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 dark:border-teal-500 dark:bg-teal-950/40 dark:text-slate-100"
                  : "rounded-lg border border-slate-200 bg-slate-50 p-3 text-left text-slate-800 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 dark:border-slate-700 dark:bg-slate-800/50 dark:text-slate-200 dark:hover:bg-slate-800"
              }
            >
              <div className="text-sm font-medium">{preset.label}</div>
              <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-300">
                {preset.description}
              </p>
            </button>
          );
        })}
      </div>

      <div className="space-y-2 border-t border-slate-200 pt-3 dark:border-slate-800">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400">
          Granular Overrides
        </h3>
        <div className="grid gap-2 sm:grid-cols-2">
          {FLAG_LABELS.map(({ key, label }) => {
            const checked = Boolean(policy.effective[key]);
            return (
              <label
                key={key}
                className="flex cursor-pointer items-center justify-between gap-2 rounded-md border border-slate-200 px-3 py-2 text-xs text-slate-800 dark:border-slate-700 dark:text-slate-200"
              >
                <span>{label}</span>
                <input
                  type="checkbox"
                  checked={checked}
                  disabled={saving}
                  onChange={(event) =>
                    void persist(policy.level, {
                      ...policy.overrides,
                      [key]: event.target.checked,
                    })
                  }
                  className="h-4 w-4 rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                />
              </label>
            );
          })}
        </div>
      </div>

      {error && (
        <p role="alert" className="text-xs text-rose-700 dark:text-rose-400">
          {error}
        </p>
      )}
    </section>
  );
}
