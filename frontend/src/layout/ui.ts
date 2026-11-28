import type { components } from "../api/schema";

export const smallButtonClass =
  "rounded-md bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50";
export const dangerButtonClass = "text-sm text-red-600 hover:underline";
export const selectClass =
  "rounded-md border border-neutral-300 bg-white px-2 py-1 text-sm focus:border-indigo-600 focus:outline-none focus:ring-1 focus:ring-indigo-600";

export const roleLabels: Record<components["schemas"]["RoleEnum"], string> = {
  owner: "Proprietário",
  member: "Membro",
  viewer: "Leitor",
};
