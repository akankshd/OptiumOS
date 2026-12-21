import { type ReactNode, useEffect, useState } from "react";
import { Ask } from "./Ask";
import { commitUrl, type Loaded, useResults } from "./data";
import { FixDetail } from "./FixDetail";
import { FixList } from "./FixList";
import { ReplayPage } from "./ReplayPage";
import type { Build, Current, Explanations, Replay, Summaries, Tuning } from "./types";

function useHash() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const update = () => setHash(window.location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return hash;
}

export function Show<T>({
  result,
  command,
  children,
}: {
  result: Loaded<T>;
  command: string;
  children: (data: T) => ReactNode;
}) {
  if (result.state === "loading") return <p role="status">Loading results</p>;
  if (result.state === "missing")
    return (
      <p className="notice">
        Not measured yet. Run <code>{command}</code> to create these results.
      </p>
    );
  if (result.state === "failed")
    return (
      <p className="notice" role="alert">
        The results could not be loaded: {result.message}. Reload the page to try again.
      </p>
    );
  return children(result.data);
}

export function App() {
  const hash = useHash();
  const current = useResults<Current>("current.json");
  const replay = useResults<Replay>("replay.json");
  const tuning = useResults<Tuning>("tuning.json");
  const explanations = useResults<Explanations>("explanations.json");
  const build = useResults<Build>("build.json");
  const summaries = useResults<Summaries>("summaries.json");

  const onReplay = hash === "#/replay";
  const sha = hash.startsWith("#/fix/") ? hash.slice("#/fix/".length) : null;
  useEffect(() => {
    if (sha || onReplay) window.scrollTo(0, 0);
  }, [sha, onReplay]);

  return (
    <>
      <header className="site">
        <a className="name" href="#/">
          OptiumOS
        </a>
        <nav aria-label="Main">
          <a href="#/" aria-current={!onReplay ? "page" : undefined}>
            Missing fixes
          </a>
          <a href="#/replay" aria-current={onReplay ? "page" : undefined}>
            Replay test
          </a>
          <a href="https://github.com/akankshd/OptiumOS">Source</a>
        </nav>
      </header>
      <main>
        {onReplay ? (
          <ReplayPage replay={replay} tuning={tuning} explanations={explanations} />
        ) : (
          <Show result={current} command="optiumos find">
            {(data) => {
              const fix = sha && data.fixes.find((f) => f.sha === sha);
              if (fix)
                return (
                  <FixDetail
                    fix={fix}
                    current={data}
                    explanations={explanations}
                    build={build.state === "ready" ? build.data : null}
                    summaries={summaries.state === "ready" ? summaries.data : null}
                  />
                );
              if (sha && /^[0-9a-f]{12,40}$/.test(sha))
                return (
                  <>
                    <h1>Commit {sha.slice(0, 12)}</h1>
                    <p>
                      This commit is not in the list of missing fixes, but you can still ask about
                      it. <a href={commitUrl(sha)}>View the commit</a>
                    </p>
                    <Ask key={sha} sha={sha} />
                  </>
                );
              if (sha)
                return (
                  <p className="notice">
                    This fix is not in the current list. <a href="#/">See all missing fixes</a>
                  </p>
                );
              return (
                <FixList current={data} build={build.state === "ready" ? build.data : null} />
              );
            }}
          </Show>
        )}
      </main>
    </>
  );
}
