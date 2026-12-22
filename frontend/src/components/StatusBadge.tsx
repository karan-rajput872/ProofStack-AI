interface StatusBadgeProps {
  label: string;
  tone: "emerald" | "amber" | "zinc" | "rose";
}

const TONE_CLASSES: Record<StatusBadgeProps["tone"], string> = {
  emerald: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  amber: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  zinc: "border-zinc-700 bg-zinc-800/80 text-zinc-300",
  rose: "border-rose-500/30 bg-rose-500/10 text-rose-300",
};

export function StatusBadge({ label, tone }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]}`}
    >
      {label}
    </span>
  );
}
