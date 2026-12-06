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
