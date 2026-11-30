import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { TriangleAlert } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { getSources, type ApiError } from "@/lib/api";
import type { SourcesResponse } from "@/lib/types";
import { sectionLabel } from "@/lib/format";

export default function SourcesPage() {
  const q = useQuery<SourcesResponse, ApiError>({ queryKey: ["sources"], queryFn: getSources, staleTime: 10 * 60_000 });
  const [filter, setFilter] = useState("");
  const needle = filter.trim().toLowerCase();

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Sources</h1>
        <p className="mt-1 text-sm text-muted-foreground">The Acts behind the answers, section by section.</p>
      </div>

      {q.isPending && (
        <div role="status" aria-label="Loading sources" className="space-y-3">
          <Skeleton className="h-8 w-2/3" />
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-full" />
          <Skeleton className="h-5 w-5/6" />
        </div>
      )}

      {q.isError && (
        <Alert variant="destructive">
          <TriangleAlert className="h-4 w-4" aria-hidden="true" />
          <AlertTitle>Could not load the sources</AlertTitle>
          <AlertDescription>
            <p>{q.error.detail}</p>
            <Button variant="outline" size="sm" className="mt-3" onClick={() => void q.refetch()}>
              Try again
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {q.data && q.data.documents.length === 0 && (
        <p className="rounded-lg border border-dashed p-6 text-center">No Acts have been loaded yet.</p>
      )}

      {q.data && q.data.documents.length > 0 && (
        <>
          <div className="space-y-2">
            <Label htmlFor="section-filter">Filter sections</Label>
            <Input
              id="section-filter"
              type="search"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Section number or title"
            />
          </div>
          {q.data.documents.map((doc) => {
            const sections = needle
              ? doc.sections.filter((s) => `${s.section_number} ${s.section_title ?? ""} ${s.part ?? ""} ${s.chapter ?? ""}`.toLowerCase().includes(needle))
              : doc.sections;
            return (
              <section key={doc.short_name} aria-labelledby={`doc-${doc.short_name}`} className="space-y-2">
                <h2 id={`doc-${doc.short_name}`} className="text-lg font-semibold">
                  {doc.act_name}
                </h2>
                <p className="flex flex-wrap gap-2 text-sm">
                  <Badge variant="secondary">Version: {doc.source_version}</Badge>
                  {doc.effective_date && <Badge variant="outline">Effective {doc.effective_date}</Badge>}
                </p>
                {sections.length === 0 ? (
                  <p className="text-sm text-muted-foreground">No sections match your filter.</p>
                ) : (
                  <ul className="divide-y rounded-lg border">
                    {sections.map((s) => (
                      <li key={s.section_key}>
                        <Link
                          to={`/sources/${encodeURIComponent(s.section_key)}`}
                          className="block px-3 py-2 text-sm hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
                        >
                          <span className="font-medium">{sectionLabel(s.section_number)}</span>
                          {s.section_title ? <span>: {s.section_title}</span> : null}
                          {(s.part || s.chapter) && (
                            <span className="block text-xs text-muted-foreground">{[s.chapter, s.part].filter(Boolean).join(" · ")}</span>
                          )}
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            );
          })}
        </>
      )}
    </div>
  );
}
