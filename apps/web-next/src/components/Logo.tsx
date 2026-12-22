/** The Portline mark and wordmark, drawn inline so it follows the theme colours. */
export function Logo({ className = "", hideTextOnPhone = false }: { className?: string; hideTextOnPhone?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-2 ${className}`}>
      <svg viewBox="0 0 64 60" className="h-8 w-8 flex-none" aria-hidden="true">
        <g transform="translate(2,2)">
          <path fill="var(--accent)" d="M0 56V32Q0 20 12 20h20v13H17v23z" />
          <path fill="var(--accent)" d="M22 56V40q0-8 8-8h30V8H26q-9 0-9 9v3H4v-4Q4 0 22 0h38v45H35v11z" />
        </g>
      </svg>
      <span className={`font-display text-[25px] font-extrabold tracking-tight ${hideTextOnPhone ? "hidden sm:inline" : ""}`}>Portline</span>
    </span>
  );
}
