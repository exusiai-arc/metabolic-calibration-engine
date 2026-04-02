interface StatCardProps {
  title: string;
  value: string | number;
  unit: string;
  color?: string;
  subtitle?: string;
}

export default function StatCard({
  title,
  value,
  unit,
  color = "#a3e635",
  subtitle,
}: StatCardProps) {
  return (
    <div className="bg-surface-raised border border-border-faint rounded-xl px-4 py-4 flex-1 min-w-[140px]">
      <div className="text-[10px] text-muted uppercase tracking-widest font-semibold mb-1">
        {title}
      </div>
      <div className="flex items-baseline gap-1">
        <span
          className="text-2xl font-bold font-mono"
          style={{ color }}
        >
          {value}
        </span>
        <span className="text-xs text-muted">{unit}</span>
      </div>
      {subtitle && (
        <div className="text-[10px] text-muted mt-1">{subtitle}</div>
      )}
    </div>
  );
}
