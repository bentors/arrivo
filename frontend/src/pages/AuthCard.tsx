import type { ReactNode } from "react";
import { Logo } from "../layout/Logo";

export const inputClass =
  "mt-1 block w-full rounded-md border border-line-strong bg-white px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent";
export const buttonClass =
  "w-full rounded-md bg-accent px-3 py-2.5 text-sm font-semibold text-white hover:bg-accent-strong disabled:opacity-50";
export const linkClass = "text-accent hover:underline";

export function AuthCard({
  title,
  children,
  footer,
}: {
  title: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-6 bg-ground p-4">
      <Logo />
      <div className="w-full max-w-sm rounded-lg border border-line bg-white p-6">
        <h1 className="mb-4 text-2xl font-bold font-stretch-semi-expanded tracking-tight text-ink">{title}</h1>
        {children}
      </div>
      {footer && <div className="text-sm text-muted">{footer}</div>}
    </main>
  );
}
