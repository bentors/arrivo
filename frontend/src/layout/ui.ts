import type { components } from "../api/schema";

export const smallButtonClass =
  "rounded-md bg-accent px-4 py-2.5 text-sm font-semibold text-white hover:bg-accent-strong disabled:opacity-50";
export const dangerButtonClass = "text-sm text-danger hover:underline";
export const selectClass =
  "rounded-md border border-line-strong bg-white px-2.5 py-2 text-sm text-ink focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent";

export const roleLabels: Record<components["schemas"]["RoleEnum"], string> = {
  owner: "Proprietário",
  member: "Membro",
  viewer: "Leitor",
};

const pill = "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[13px] font-semibold";
const statusClasses: Record<components["schemas"]["ClockStatusEnum"], string> = {
  on_track: `${pill} text-on-track bg-on-track-soft`,
  at_risk: `${pill} text-at-risk bg-at-risk-soft`,
  breached: `${pill} text-breached bg-breached-soft`,
  met: `${pill} text-met bg-met-soft`,
  missed: `${pill} text-missed bg-missed-soft`,
  canceled: `${pill} text-canceled bg-canceled-soft`,
};
export const statusBadgeClass = (status: components["schemas"]["ClockStatusEnum"]) =>
  statusClasses[status];
