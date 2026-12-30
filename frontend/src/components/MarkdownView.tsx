import React from "react";
import type { CitationItem } from "../types/api";

/** Safe structured Markdown renderer with clickable amber [S#] citation pills. */
export function MarkdownView({
  content,
  citations = [],
  onSelectCitation,
}: {
  content: string;
  citations?: CitationItem[];
  onSelectCitation?: (cit: CitationItem) => void;
}) {
  const citMap = new Map(citations.map((c) => [c.marker, c]));

  const renderInline = (text: string, keyPrefix: string) => {
    const parts = text.split(/(\[S\d+\]|\*\*[^*]+\*\*|`[^`]+`)/g);
    return parts.map((part, idx) => {
      const mCit = part.match(/^\[(S\d+)\]$/);
      if (mCit) {
        const marker = mCit[1];
        const cit = citMap.get(marker);
        return (
          <button
            key={`${keyPrefix}-${idx}`}
            type="button"
            onClick={() => cit && onSelectCitation?.(cit)}
            className="inline-flex items-center mx-0.5 px-1.5 py-0 rounded bg-amber/15 border border-amber/40 text-amber font-mono text-[11px] hover:bg-amber/25 transition-colors align-baseline"
            title={cit ? `${cit.document_title} (p.${cit.page_number})` : marker}
          >
            {marker}
          </button>
        );
      }
      if (part.startsWith("**") && part.endsWith("**")) {
        return <strong key={`${keyPrefix}-${idx}`} className="font-semibold text-ink">{part.slice(2, -2)}</strong>;
      }
      if (part.startsWith("`") && part.endsWith("`")) {
        return (
          <code key={`${keyPrefix}-${idx}`} className="px-1 py-0.5 rounded bg-canvas border border-rule font-mono text-xs text-blue-300">
            {part.slice(1, -1)}
          </code>
        );
      }
      return <React.Fragment key={`${keyPrefix}-${idx}`}>{part}</React.Fragment>;
    });
  };

  // Split out fenced code blocks first
  const blocks = content.split(/(```[\s\S]*?```)/g);
  return (
    <div className="space-y-2 text-sm leading-relaxed text-ink/95">
      {blocks.map((blk, bIdx) => {
        if (blk.startsWith("```") && blk.endsWith("```")) {
          const inner = blk.slice(3, -3).replace(/^[a-zA-Z0-9_-]+\n/, "");
          return (
            <pre key={bIdx} className="overflow-x-auto rounded-md bg-canvas border border-rule p-3 font-mono text-xs text-ink/90">
              {inner}
            </pre>
          );
        }
        const lines = blk.split("\n");
        return (
          <div key={bIdx} className="space-y-1.5">
            {lines.map((line, lIdx) => {
              const trimmed = line.trim();
              if (!trimmed) return null;
              if (trimmed.startsWith("### ")) {
                const heading = trimmed.slice(4);
                const tone = heading.includes("Conflicting")
                  ? "text-amber border-amber/30"
                  : heading.includes("Insufficient")
                    ? "text-crimson border-crimson/30"
                    : heading.includes("Directly")
                      ? "text-emerald border-emerald/30"
                      : "text-blue-300 border-cobalt/30";
                return (
                  <h3 key={lIdx} className={`mt-3 pt-2 border-t font-semibold text-xs tracking-wide ${tone}`}>
                    {heading}
                  </h3>
                );
              }
              if (trimmed.startsWith("> ")) {
                return (
                  <div key={lIdx} className="border-l-2 border-amber bg-amber/10 px-3 py-1.5 rounded-r text-xs text-amber">
                    {renderInline(trimmed.slice(2), `${bIdx}-${lIdx}`)}
                  </div>
                );
              }
              if (trimmed.startsWith("- ")) {
                return (
                  <div key={lIdx} className="flex gap-2 pl-1">
                    <span className="text-muted select-none">•</span>
                    <span className="flex-1">{renderInline(trimmed.slice(2), `${bIdx}-${lIdx}`)}</span>
                  </div>
                );
              }
              if (trimmed.startsWith("|")) {
                return (
                  <div key={lIdx} className="font-mono text-xs text-ink/85 overflow-x-auto whitespace-pre">
                    {trimmed}
                  </div>
                );
              }
              return <p key={lIdx}>{renderInline(trimmed, `${bIdx}-${lIdx}`)}</p>;
            })}
          </div>
        );
      })}
    </div>
  );
}
