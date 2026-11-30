import { Link } from "react-router-dom";
import { TriangleAlert } from "lucide-react";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import ConfidenceBadge from "@/components/ConfidenceBadge";
import type { AskState } from "@/hooks/useAskStream";
import { groupBySection } from "@/lib/citations";
import { sectionLabel } from "@/lib/format";

interface Props {
  state: AskState;
  onRetry?: () => void;
}

export default function AnswerCard({ state, onRetry }: Props) {
  const { status, searching, text, citations, confidence, error, errorKind, retryAfter } = state;
  const streaming = status === "streaming" || status === "checking";
  const finished = status === "done";
  const lowOrUncited = finished && (confidence === "low" || citations.length === 0);

  return (
    <article aria-label="Answer" className="rounded-lg border p-4">
      <div aria-live="polite" aria-busy={streaming} className="space-y-3">
        {searching && (
          <p className="text-sm text-muted-foreground" role="status">
            Searching the Acts…
          </p>
        )}
        {text && <p className="whitespace-pre-wrap leading-relaxed">{text}</p>}
        {status === "checking" && !searching && (
          <p className="text-sm text-muted-foreground" role="status">
            Checking citations…
          </p>
        )}
        {finished && confidence && (
          <p className="flex items-center gap-2">
            <ConfidenceBadge confidence={confidence} />
          </p>
        )}
      </div>

      {lowOrUncited && (
        <Alert variant="warning" className="mt-4">
          <TriangleAlert className="h-4 w-4" aria-hidden="true" />
          <AlertTitle>Check this answer yourself</AlertTitle>
          <AlertDescription>
            {citations.length === 0
              ? "No citations could be verified against the Acts, so treat this answer with caution."
              : "The Acts only partly support this answer. Read the cited sections before relying on it."}
          </AlertDescription>
        </Alert>
      )}

      {finished && citations.length > 0 && (
        <section className="mt-4" aria-label="Citations">
          <h3 className="text-sm font-semibold">Citations</h3>
          <Accordion type="multiple">
            {groupBySection(citations).map((c) => (
              <AccordionItem key={c.section_key} value={c.section_key}>
                <AccordionTrigger>
                  {c.act}, {sectionLabel(c.section)}
                  {c.quotes.length > 1 ? ` (${c.quotes.length} quotes)` : ""}
                </AccordionTrigger>
                <AccordionContent className="space-y-2">
                  {c.quotes.map((quote, i) => (
                    <blockquote key={i} className="border-l-4 border-foreground pl-3 text-sm italic">
                      {quote}
                    </blockquote>
                  ))}
                  <Link
                    className="mt-2 inline-block rounded-sm text-sm font-medium underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    to={`/sources/${encodeURIComponent(c.section_key)}?q=${encodeURIComponent(c.quotes[0] ?? "")}`}
                  >
                    Read section
                  </Link>
                </AccordionContent>
              </AccordionItem>
            ))}
          </Accordion>
        </section>
      )}

      {status === "error" && (
        <Alert variant="destructive" className="mt-4">
          <TriangleAlert className="h-4 w-4" aria-hidden="true" />
          <AlertTitle>{errorKind === "rate_limit" ? "You have asked a lot of questions" : "That did not work"}</AlertTitle>
          <AlertDescription>
            <p>
              {errorKind === "rate_limit"
                ? (error ?? "You have reached the hourly limit. Please try again later.")
                : (error ?? "Something went wrong.")}
            </p>
            {errorKind === "rate_limit" && retryAfter ? (
              <p className="mt-1">Try again in about {Math.ceil(retryAfter / 60)} minute(s).</p>
            ) : null}
            {errorKind !== "rate_limit" && errorKind !== "invalid" && onRetry && (
              <Button variant="outline" size="sm" className="mt-3" onClick={onRetry}>
                Try again
              </Button>
            )}
          </AlertDescription>
        </Alert>
      )}
    </article>
  );
}
