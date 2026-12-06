/** The arrow reaching the finish line, plus the wordmark. */
export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="8" fill="#1F5FA8" />
        <path
          d="M7 16h13M15 11l5 5-5 5"
          fill="none"
          stroke="#fff"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path d="M25 8v16" stroke="#fff" strokeWidth="3" strokeLinecap="round" />
      </svg>
      <span className="text-2xl font-extrabold font-stretch-expanded tracking-tight text-ink">
        arrivo
      </span>
    </span>
  );
}
