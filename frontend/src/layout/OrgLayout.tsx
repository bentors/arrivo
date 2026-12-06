import { useQuery } from "@tanstack/react-query";
import { Link, NavLink, Outlet, useMatch, useNavigate, useParams } from "react-router";
import { api } from "../api/client";
import { useLogout } from "../auth/useLogout";
import { useMe } from "../auth/useMe";
import { Logo } from "./Logo";
import { roleLabels, selectClass } from "./ui";

const navClass = ({ isActive }: { isActive: boolean }) =>
  isActive
    ? "rounded-md bg-white px-3 py-2.5 font-semibold text-ink shadow-[inset_3px_0_0_var(--color-accent)]"
    : "rounded-md px-3 py-2.5 text-ink-soft hover:bg-white/60 hover:text-ink";

const fieldClass = "flex flex-col gap-1 text-[13px] text-muted";

export function OrgLayout() {
  const { orgId = "" } = useParams();
  const storeId = useMatch("/o/:orgId/stores/:storeId/*")?.params.storeId;
  const { data: me } = useMe();
  const navigate = useNavigate();
  const { logout, failed: logoutError } = useLogout();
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

  if (!me || !membership) {
    return (
      <p className="p-8 text-sm text-ink-soft">
        Organização não encontrada.{" "}
        <Link to="/" className="text-accent hover:underline">
          Voltar
        </Link>
      </p>
    );
  }

  const store = `/o/${orgId}/stores/${storeId}`;

  return (
    <div className="flex min-h-screen flex-wrap bg-ground">
      <aside className="flex w-full flex-col gap-7 border-b border-line px-5 py-6 md:w-64 md:border-r md:border-b-0">
        <Logo />
        <div className="flex flex-col gap-2.5">
          <label className={fieldClass}>
            Organização
            <select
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
          </label>
          <label className={fieldClass}>
            Loja
            <select
              value={storeId ?? ""}
              onChange={(e) => navigate(`/o/${orgId}/stores/${e.target.value}/api-keys`)}
              className={selectClass}
            >
              <option value="" disabled>
                Escolha uma loja
              </option>
              {stores.data?.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        {storeId && (
          <nav aria-label="Loja" className="flex flex-col gap-0.5 text-[15px]">
            <NavLink to={`${store}/sla`} className={navClass}>
              Prazos
            </NavLink>
            <NavLink to={`${store}/alerts`} className={navClass}>
              Alertas
            </NavLink>
            <NavLink to={`${store}/api-keys`} className={navClass}>
              Chaves de API
            </NavLink>
            <NavLink to={`${store}/rejected-events`} className={navClass}>
              Eventos rejeitados
            </NavLink>
          </nav>
        )}
        <nav aria-label="Organização" className="flex flex-col gap-0.5 text-[15px]">
          <NavLink to={`/o/${orgId}/stores`} end className={navClass}>
            Lojas
          </NavLink>
          {membership.role === "owner" && (
            <NavLink to={`/o/${orgId}/invites`} className={navClass}>
              Convites
            </NavLink>
          )}
        </nav>
        <div className="flex flex-col gap-1 text-[13px] text-muted md:mt-auto">
          <span className="break-all">{me.email}</span>
          <span>{roleLabels[membership.role]}</span>
          <button
            type="button"
            onClick={logout}
            className="self-start py-2 text-sm text-accent hover:underline"
          >
            Sair
          </button>
          {logoutError && (
            <p role="alert" className="text-sm text-danger">
              Não foi possível sair. Tente novamente.
            </p>
          )}
        </div>
      </aside>
      <main className="min-w-0 flex-[999_1_560px] px-6 py-10 md:px-14 md:py-12">
        <div className="max-w-4xl">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
