import { useMe } from "./useMe";

/** Fails closed: only owners and members may write. */
export const canWrite = (role: string | undefined) => role === "owner" || role === "member";

/** The signed-in user's role in the org, or undefined when not a member. */
export function useRole(orgId: string | undefined) {
  const { data: me } = useMe();
  return me?.memberships.find((m) => m.organization.id === orgId)?.role;
}
