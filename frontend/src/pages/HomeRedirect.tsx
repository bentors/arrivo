import { Navigate } from "react-router";
import { useLogout } from "../auth/useLogout";
import { useMe } from "../auth/useMe";

export function HomeRedirect() {
  const { data: me } = useMe();
  const { logout, failed } = useLogout();
  const org = me?.memberships[0]?.organization;
  if (org) return <Navigate to={`/o/${org.id}/stores`} replace />;
  return (
    <div className="p-8 text-sm text-ink-soft">
      <p>Você ainda não participa de nenhuma organização.</p>
      <button type="button" onClick={logout} className="mt-2 text-accent hover:underline">
        Sair
      </button>
      {failed && (
        <p role="alert" className="mt-2 text-danger">
          Não foi possível sair. Tente novamente.
        </p>
      )}
    </div>
  );
}
