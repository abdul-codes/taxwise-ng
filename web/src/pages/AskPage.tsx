import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import AnswerCard from "@/components/AnswerCard";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { EXAMPLES } from "@/lib/examples";
import { useAskStream, type AskState } from "@/hooks/useAskStream";

const MIN = 3;
const MAX = 500;

export default function AskPage() {
  const { state, ask, retry } = useAskStream();
  const [history, setHistory] = useState<AskState[]>([]);
  const [value, setValue] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  const busy = state.status === "streaming" || state.status === "checking";
  const trimmed = value.trim().length;
  const valid = trimmed >= MIN && trimmed <= MAX;

  function submit() {
    if (!valid || busy) return;
    if (state.question && (state.status === "done" || state.text)) setHistory((h) => [...h, state]);
    void ask(value.trim());
    setValue("");
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    submit();
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Ask about Nigerian tax law</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Answers come from the Acts loaded in Sources, with citations you can check.
        </p>
      </div>

      <section aria-label="Conversation" className="space-y-6">
        {history.map((h, i) => (
          <div key={i} className="space-y-3">
            <p className="ml-auto max-w-[85%] rounded-lg bg-primary px-4 py-2 text-primary-foreground">{h.question}</p>
            <AnswerCard state={h} />
          </div>
        ))}
        {state.question && (
          <div className="space-y-3">
            <p className="ml-auto max-w-[85%] rounded-lg bg-primary px-4 py-2 text-primary-foreground">{state.question}</p>
            <AnswerCard state={state} onRetry={retry} />
          </div>
        )}
      </section>

      <section aria-label="Example questions">
        <h2 className="mb-2 text-sm font-semibold">Try an example</h2>
        <ul className="flex flex-wrap gap-2">
          {EXAMPLES.map((q) => (
            <li key={q}>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-auto whitespace-normal py-2 text-left"
                onClick={() => {
                  setValue(q);
                  ref.current?.focus();
                }}
              >
                {q}
              </Button>
            </li>
          ))}
        </ul>
      </section>

      <form onSubmit={onSubmit} className="space-y-2">
        <Label htmlFor="question">Your question</Label>
        <Textarea
          id="question"
          ref={ref}
          value={value}
          maxLength={MAX}
          rows={3}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={onKeyDown}
          aria-describedby="question-help question-count"
        />
        <p id="question-help" className="text-sm text-muted-foreground">
          Please do not include personal details such as your name, TIN or account numbers. Questions are logged. Press Enter to send, Shift+Enter for a new line.
        </p>
        <div className="flex items-center justify-between gap-2">
          <p id="question-count" className="text-sm text-muted-foreground">
            {value.length}/{MAX} characters (minimum {MIN})
          </p>
          <Button type="submit" disabled={!valid || busy}>
            Ask
          </Button>
        </div>
      </form>
    </div>
  );
}
