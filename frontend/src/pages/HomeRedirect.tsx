import { Navigate } from "react-router";
import { useMe } from "../auth/useMe";

export function HomeRedirect() {
  const { data: me } = useMe();
  const org = me?.memberships[0]?.organization;
  if (org) return <Navigate to={`/o/${org.id}/stores`} replace />;
  return (
    <p className="p-8 text-sm text-neutral-700">
      Você ainda não participa de nenhuma organização.
    </p>
  );
}
