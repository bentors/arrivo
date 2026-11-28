import { useParams } from "react-router";
import { useMe } from "../auth/useMe";

// Replaced by the stores UI in Task 9.
export function OrgPlaceholder() {
  const { orgId } = useParams();
  const { data: me } = useMe();
  const org = me?.memberships.find((m) => m.organization.id === orgId)?.organization;
  return (
    <p className="p-8 text-sm text-neutral-700">{org?.name ?? "Organização não encontrada"}</p>
  );
}
