export type Status = "clean" | "conflict" | "error";
export type Severity = "security" | "serious" | "normal";

export interface Branch {
  url: string;
  branch: string;
  sha: string;
  date: string;
}

export interface SourceInfo {
  generated_at: string;
  data_fetched_at: string;
  used_fallback: boolean;
  target: Branch;
  source: Branch;
  subsystem: string[];
  weights: Record<string, number>;
}

export interface Fix {
  rank: number;
  sha: string;
  subject: string;
  author: string;
  date: string;
  message: string;
  reason: string;
  subsystem: string;
  severity: Severity;
  cve: string | null;
  score: number;
  breakdown: Record<string, number>;
  status: Status;
  error: string;
  files: string[];
  changed_lines: number;
  conflict_files: string[];
  hunks: Record<string, string>;
  prerequisites: string[];
}

export interface Current extends SourceInfo {
  counts: { missing: number; clean: number; conflict: number; error: number; dropped: number };
  fixes: Fix[];
}

export interface Scores {
  precision_at_10: number | null;
  precision_at_25: number | null;
  precision_at_50: number | null;
  recall_at_50: number | null;
}

export type Method = "optiumos" | "cc_stable_first" | "newest_first" | "random";

export interface Summary {
  dates: string[];
  listed: number;
  backported: number;
  unique_backported: number;
  routes: { individual_pick: number; stable_merge: number };
  scores: Record<Method, Scores>;
  finder_recall: Record<string, { listed: number; total: number; recall: number | null }>;
  clean_prediction: { checked: number; matched: number; rate: number | null };
}

export interface ReplayDate {
  date: string;
  listed: number;
  backported: number;
  routes: { individual_pick: number; stable_merge: number };
}

export interface Replay extends SourceInfo {
  summary: Summary;
  dates: ReplayDate[];
}

export interface Tuning {
  default_weights: Record<string, number>;
  tuned_weights: Record<string, number>;
  later_dates: { default: Summary; tuned: Summary };
}

export interface Explanation {
  sha: string;
  subject: string;
  kind: "current" | "replay";
  label: string;
  model: string;
  error?: string;
  why_it_conflicts?: string;
  suggested_change?: string | null;
  prerequisites?: string[];
  confidence?: string;
  risks?: string;
  diff_applies?: boolean | null;
  similarity?: number;
}

export interface ExplanationGroup {
  conflicts: number;
  valid_answers: number;
  suggested_diffs: number;
  diffs_that_apply: number;
  compared_with_engineer: number;
  mean_similarity: number | null;
  mean_original_similarity: number | null;
}

export interface Explanations {
  model: string;
  training_cutoff: string;
  groups: Record<string, ExplanationGroup>;
  explanations: Explanation[];
}

export interface Summaries {
  label: string;
  model: string;
  summaries: Record<string, { what: string; risk: string }>;
}

export interface Build {
  target_sha: string;
  results: { sha: string; subject: string; status: string; detail: string }[];
  boot: { status: string; detail: string };
}
