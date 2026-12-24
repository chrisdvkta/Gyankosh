"use client";
import type { ReactNode } from "react";
import ThoughtLine from "./react-bits/ThoughtLine";

/** Shown while the model works. No shimmer: it repaints without pause and would take CPU time from the model. */
export function Working({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <ThoughtLine label={label} collapsible={false} showTimer={false} elapsed={0} shimmer={false} fontSize={18} glyphColor="var(--blue)" />
      <p className="text-soft">{children}</p>
    </div>
  );
}
