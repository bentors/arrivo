import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link,NavLink, Outlet, useMatch, useNavigate, useParams } from "react-router";
import { api } from "../api/client";
import { useMe } from "../auth/useMe";
import { roleLabels, selectClass } from "./ui";

const navClass = ({ isActive }: { isActive: boolean }) =>
  isActive ? "font-medium text-neutral-900" : "text-neutral-600 hover:text-neutral-900";

export function OrgLayout() {
  const { orgId = "" } = useParams();
  const storeMatch = useMatch("/o/:orgId/stores/:storeId/api-keys");
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [logoutError, setLogoutError] = useState(false);
  const membership = me?.memberships.find((m) => m.organization.id === orgId);
  const stores = useQuery({
    queryKey: ["stores", orgId],
    enabled: !!membership,
    queryFn: async () => {
      const { data } = await api.GET("/api/orgs/{org_id}/stores/", {
        params: { path: { org_id: orgId } },
      });
      if (!data) throw new Error("stores failed");
      return data;
    },
  });

  async function logout() {
    const res = await api.POST("/api/auth/logout/").catch(() => undefined);
    if (!res?.response.ok) {
      setLogoutError(true);
      return;
    }
    setLogoutError(false);
    queryClient.setQueryData(["me"], null);
    queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
    navigate("/login");
  }

  if (!me || !membership) {
    return (
      <p className="p-8 text-sm text-neutral-700">
        Organização não encontrada.{" "}
        <Link to="/" className="text-indigo-600 hover:underline">
          Voltar
        </Link>
      </p>
    );
  }

  return (
    <div className="min-h-screen bg-neutral-50">
      <header className="flex flex-wrap items-center gap-4 border-b border-neutral-200 bg-white px-6 py-3">
        <select
          aria-label="Organização"
          value={orgId}
          onChange={(e) => navigate(`/o/${e.target.value}/stores`)}
          className={selectClass}
        >
          {me.memberships.map((m) => (
            <option key={m.organization.id} value={m.organization.id}>
              {m.organization.name}
            </option>
          ))}
        </select>
        <select
          aria-label="Loja"
          value={storeMatch?.params.storeId ?? ""}
          onChange={(e) => navigate(`/o/${orgId}/stores/${e.target.value}/api-keys`)}
          className={selectClass}
        >
          <option value="" disabled>
            Loja…
          </option>
          {stores.data?.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        <nav className="flex gap-4 text-sm">
          <NavLink to={`/o/${orgId}/stores`} end className={navClass}>
            Lojas
          </NavLink>
          {membership.role === "owner" && (
            <NavLink to={`/o/${orgId}/invites`} className={navClass}>
              Convites
            </NavLink>
          )}
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm text-neutral-600">
          <span>
            {me.email} · {roleLabels[membership.role]}
          </span>
          <button type="button" onClick={logout} className="text-indigo-600 hover:underline">
            Sair
          </button>
        </div>
      </header>
      {logoutError && (
        <p role="alert" className="px-6 pt-3 text-sm text-red-600">
          Não foi possível sair. Tente novamente.
        </p>
      )}
      <main className="mx-auto max-w-3xl p-6">
        <Outlet />
      </main>
    </div>
  );
}
