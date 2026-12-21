import { type FormEvent, useEffect, useState } from "react";

const API = "https://www.akankshd.com/api/optiumos";
const MAX_MESSAGES = 7;

interface Message {
  role: "user" | "model";
  text: string;
}

const REPORT_IDEAS = [
  "Which missing fix matters most, and why?",
  "What does a conflict mean here?",
  "How good is the ranking really?",
];
const COMMIT_IDEAS = [
  "Explain this commit simply",
  "What could go wrong without it?",
  "What should a reviewer check?",
];

/** Chat about the whole report, or about one commit when `sha` is given. */
export function Ask({ sha }: { sha?: string }) {
  const [ready, setReady] = useState<boolean | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(API)
      .then((response) => response.json())
      .then((data: { ready?: boolean }) => setReady(data.ready === true))
      .catch(() => setReady(false));
  }, []);

  const ask = async (question: string) => {
    const hash = question.trim().toLowerCase();
    if (!sha && /^[0-9a-f]{12,40}$/.test(hash)) {
      window.location.hash = `#/fix/${hash}`;
      return;
    }
    const next: Message[] = [...messages, { role: "user", text: question.trim() }];
    setBusy(true);
    setError("");
    try {
      const response = await fetch(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sha, messages: next.slice(-MAX_MESSAGES) }),
      });
      const data = (await response.json()) as { answer?: string; error?: string };
      if (data.answer) {
        setMessages([...next, { role: "model", text: data.answer }]);
        setText("");
      } else {
        setError(data.error ?? "No answer came back. Try again in a minute.");
      }
    } catch {
      setError("The assistant could not be reached. Check your connection and try again.");
    }
    setBusy(false);
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (text.trim() && !busy) void ask(text);
  };

  return (
    <section className="ask" aria-label="Ask the assistant">
      <h2>{sha ? "Ask about this commit" : "Ask about any fix"}</h2>
      {ready === false ? (
        <p>The assistant is not available right now. Open any fix below to read about it.</p>
      ) : (
        <>
          {!sha && <p>Ask a question, or paste a mainline Linux commit hash to look into it.</p>}
          <div aria-live="polite">
            {messages.map((message, index) => (
              <p key={index} className={message.role === "user" ? "question" : "answer"}>
                {message.text}
              </p>
            ))}
            {busy && <p>Reading the {sha ? "commit" : "report"}. This can take 30 seconds.</p>}
            {error && <p className="notice">{error}</p>}
          </div>
          {messages.length === 0 && !busy && (
            <div className="ideas">
              {(sha ? COMMIT_IDEAS : REPORT_IDEAS).map((idea) => (
                <button key={idea} type="button" disabled={!ready} onClick={() => void ask(idea)}>
                  {idea}
                </button>
              ))}
            </div>
          )}
          <form onSubmit={submit}>
            <input
              aria-label="Your question"
              value={text}
              maxLength={600}
              placeholder={sha ? "Your question" : "Your question or a commit hash"}
              onChange={(event) => setText(event.target.value)}
            />
            <button type="submit" disabled={!ready || busy || !text.trim()}>
              Ask
            </button>
          </form>
          <p className="small">
            Answers are written by AI and can be wrong. Questions are sent to Google Gemini, so do
            not include anything private.
          </p>
        </>
      )}
    </section>
  );
}
