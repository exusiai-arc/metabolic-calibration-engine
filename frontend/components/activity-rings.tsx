interface ActivityRingsProps {
  move: number;      // 0-1 fill ratio
  exercise: number;  // 0-1 fill ratio
  stand: number;     // 0-1 fill ratio
}

export default function ActivityRings({ move, exercise, stand }: ActivityRingsProps) {
  const sw = 5;
  const r1 = 22;
  const r2 = 16;
  const r3 = 10;
  const circ = (r: number) => 2 * Math.PI * r;

  const pct1 = Math.min(move, 1);
  const pct2 = Math.min(exercise, 1);
  const pct3 = Math.min(stand, 1);

  return (
    <svg width={52} height={52} viewBox="0 0 50 50">
      {/* Move ring (red) */}
      <circle cx="25" cy="25" r={r1} fill="none" stroke="rgba(248,80,80,0.15)" strokeWidth={sw} />
      <circle
        cx="25" cy="25" r={r1} fill="none" stroke="#f85050" strokeWidth={sw}
        strokeDasharray={`${circ(r1) * pct1} ${circ(r1)}`}
        strokeLinecap="round" transform="rotate(-90 25 25)"
      />
      {/* Exercise ring (green) */}
      <circle cx="25" cy="25" r={r2} fill="none" stroke="rgba(163,230,53,0.15)" strokeWidth={sw} />
      <circle
        cx="25" cy="25" r={r2} fill="none" stroke="#a3e635" strokeWidth={sw}
        strokeDasharray={`${circ(r2) * pct2} ${circ(r2)}`}
        strokeLinecap="round" transform="rotate(-90 25 25)"
      />
      {/* Stand ring (blue) */}
      <circle cx="25" cy="25" r={r3} fill="none" stroke="rgba(96,165,250,0.15)" strokeWidth={sw} />
      <circle
        cx="25" cy="25" r={r3} fill="none" stroke="#60a5fa" strokeWidth={sw}
        strokeDasharray={`${circ(r3) * pct3} ${circ(r3)}`}
        strokeLinecap="round" transform="rotate(-90 25 25)"
      />
    </svg>
  );
}
