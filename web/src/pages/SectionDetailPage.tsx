import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { TriangleAlert } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, getSection } from "@/lib/api";
import { findQuote } from "@/lib/highlight";
import type { SectionDetail } from "@/lib/types";
import { sectionLabel } from "@/lib/format";

export default function SectionDetailPage() {
  const { sectionKey = "" } = useParams();
  const [params] = useSearchParams();
  const quote = params.get("q");
  const q = useQuery<SectionDetail, ApiError>({
    queryKey: ["section", sectionKey],
    queryFn: () => getSection(sectionKey),
    staleTime: 10 * 60_000,
    retry: (count, err) => err.status !== 404 && count < 2,
  });
  const markRef = useRef<HTMLElement>(null);

  const parts = useMemo(() => {
    if (!q.data) return null;
    const content = q.data.content;
    const m = quote ? findQuote(content, quote) : null;
    if (!m) return { before: content, match: null as string | null, after: "" };
    return { before: content.slice(0, m.start), match: content.slice(m.start, m.end), after: content.slice(m.end) };
  }, [q.data, quote]);

  const hasMatch = Boolean(parts?.match);
  useEffect(() => {
    if (hasMatch) markRef.current?.scrollIntoView({ block: "center" });
  }, [hasMatch]);

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <Link to="/sources" className="inline-block rounded-sm text-sm underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        Back to Sources
      </Link>

      {q.isPending && (
        <div role="status" aria-label="Loading section" className="space-y-3">
          <Skeleton className="h-8 w-2/3" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-4/5" />
        </div>
      )}

      {q.isError && q.error.status === 404 && (
        <Alert variant="warning">
          <TriangleAlert className="h-4 w-4" aria-hidden="true" />
          <AlertTitle>Section not found</AlertTitle>
          <AlertDescription>We could not find that section. Try the list of sections on the Sources page.</AlertDescription>
        </Alert>
      )}

      {q.isError && q.error.status !== 404 && (
        <Alert variant="destructive">
          <TriangleAlert className="h-4 w-4" aria-hidden="true" />
          <AlertTitle>Could not load this section</AlertTitle>
          <AlertDescription>
            <p>{q.error.detail}</p>
            <Button variant="outline" size="sm" className="mt-3" onClick={() => void q.refetch()}>
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {q.data && parts && (
        <article className="space-y-3">
          <header className="space-y-2">
            <p className="text-sm text-muted-foreground">{q.data.act_name}</p>
            <h1 className="text-2xl font-bold tracking-tight">
              {sectionLabel(q.data.section_number)}
              {q.data.section_title ? `: ${q.data.section_title}` : ""}
            </h1>
            <p className="flex flex-wrap gap-2">
              <Badge variant="secondary">Version: {q.data.source_version}</Badge>
              {q.data.page_start !== null && (
                <Badge variant="outline">
                  {q.data.page_end !== null && q.data.page_end !== q.data.page_start
                    ? `Pages ${q.data.page_start}-${q.data.page_end}`
                    : `Page ${q.data.page_start}`}
                </Badge>
              )}
            </p>
            {quote && !parts.match && (
              <p className="text-sm text-muted-foreground">The quoted text could not be located in this section.</p>
            )}
          </header>
          <div className="whitespace-pre-wrap leading-relaxed">
            {parts.before}
            {parts.match && (
              <mark ref={markRef} data-testid="quote-highlight" className="rounded-sm bg-foreground px-0.5 text-background">
                {parts.match}
              </mark>
            )}
            {parts.after}
          </div>
        </article>
      )}
    </div>
  );
}
