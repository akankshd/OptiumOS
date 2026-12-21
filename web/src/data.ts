import { useEffect, useState } from "react";

export type Loaded<T> =
  | { state: "loading" }
  | { state: "missing" }
  | { state: "failed"; message: string }
  | { state: "ready"; data: T };

export function useResults<T>(file: string): Loaded<T> {
  const [result, setResult] = useState<Loaded<T>>({ state: "loading" });
  useEffect(() => {
    fetch(`./${file}`)
      .then(async (response) => {
        const type = response.headers.get("content-type") ?? "";
        // The dev server answers unknown paths with index.html instead of a 404.
        if (response.status === 404 || type.includes("html")) {
          setResult({ state: "missing" });
        } else if (!response.ok) {
          setResult({ state: "failed", message: `the server answered ${response.status}` });
        } else {
          setResult({ state: "ready", data: (await response.json()) as T });
        }
      })
      .catch((error: unknown) => setResult({ state: "failed", message: String(error) }));
  }, [file]);
  return result;
}

export const percent = (value: number | null | undefined) =>
  value == null ? "not measured" : `${(value * 100).toFixed(1)}%`;

export const day = (iso: string) => iso.slice(0, 10);

export const commitUrl = (sha: string) => `https://github.com/torvalds/linux/commit/${sha}`;

export const SIGNAL_NAMES: Record<string, string> = {
  cc_stable: "Author asked for stable backport",
  cve: "Has a published CVE",
  serious_bug: "Serious bug type in the message",
  crash_report: "Crash trace or syzbot report",
  small_diff: "Small diff",
  clean: "Applies cleanly",
};
