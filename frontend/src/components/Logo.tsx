/** Learnix AI brand mark: the gold circuit-chip tile (same artwork as the app icon). */
export function LogoMark({ size = 36 }: { size?: number }) {
  return <img src="/favicon.svg" width={size} height={size} alt="" aria-hidden="true" className="shrink-0 drop-shadow-[0_4px_10px_rgba(201,150,26,.35)]" draggable={false} />;
}

export function Logo({ collapsed = false }: { collapsed?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <LogoMark />
      {!collapsed && (
        <div className="leading-tight">
          <p className="text-[15px] font-extrabold tracking-tight">
            Learnix <span className="bg-gradient-to-r from-[#C9961A] via-[#F2D46B] to-[#E3B930] bg-clip-text text-transparent">AI</span>
          </p>
          <p className="muted text-[10px] font-medium uppercase tracking-[.18em]">Self-learning platform</p>
        </div>
      )}
    </div>
  );
}
