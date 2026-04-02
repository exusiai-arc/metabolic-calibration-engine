import type { ReactNode } from "react";

interface SectionProps {
  title: string;
  subtitle?: string;
  children: ReactNode;
}

export default function Section({ title, subtitle, children }: SectionProps) {
  return (
    <div className="bg-surface border border-border-subtle rounded-[14px] px-5 py-5 mb-4">
      <div className="mb-3.5">
        <h2 className="text-[15px] font-semibold text-foreground font-mono">
          {title}
        </h2>
        {subtitle && (
          <p className="text-[11px] text-muted mt-0.5">{subtitle}</p>
        )}
      </div>
      {children}
    </div>
  );
}
