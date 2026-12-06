import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { canWrite as roleCanWrite, useRole } from "../auth/useRole";
import { smallButtonClass } from "../layout/ui";
import { inputClass, linkClass } from "./AuthCard";

type Store = components["schemas"]["Store"];

export function StoresPage() {
  const { orgId = "" } = useParams();
  const canWrite = roleCanWrite(useRole(orgId));
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const stores = useQuery({
    queryKey: ["stores", orgId],
    queryFn: async () => {
      const { data } = await api.GET("/api/orgs/{org_id}/stores/", {
        params: { path: { org_id: orgId } },
      });
      if (!data) throw new Error("stores failed");
      return data;
    },
  });

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const fd = new FormData(form);
    setError(null);
    try {
      const { data, response } = await api.POST("/api/orgs/{org_id}/stores/", {
        params: { path: { org_id: orgId } },
        // The generated Store type includes readonly server fields; cast.
        body: { name: String(fd.get("name")), timezone: String(fd.get("timezone")) } as Store,
      });
      if (data) {
        form.reset();
        await queryClient.invalidateQueries({ queryKey: ["stores", orgId] });
      } else if (response.status === 400) {
        setError("Dados inválidos. Confira o nome e o fuso horário.");
      } else if (response.status === 403) {
        setError("Você não tem permissão para criar lojas.");
      } else {
        setError("Não foi possível criar a loja. Tente novamente.");
      }
    } catch {
      setError("Não foi possível criar a loja. Tente novamente.");
    }
  }

  return (
    <section className="space-y-6">
      <h1 className="text-3xl font-bold font-stretch-semi-expanded tracking-tight text-ink">Lojas</h1>
      {stores.isPending && <p className="text-sm text-muted">Carregando…</p>}
      {stores.isError && (
        <p role="alert" className="text-sm text-danger">
          Não foi possível carregar as lojas.
        </p>
      )}
      {stores.data?.length === 0 && <p className="text-sm text-muted">Nenhuma loja ainda.</p>}
      <ul className="divide-y divide-line rounded-lg border border-line bg-white">
        {stores.data?.map((s) => (
          <li key={s.id} className="flex items-center justify-between px-4 py-3 text-sm">
            <span>
              <span className="font-medium text-ink">{s.name}</span>{" "}
              <span className="text-muted">{s.timezone}</span>
            </span>
            <span className="flex gap-4">
              <Link to={`/o/${orgId}/stores/${s.id}/sla`} className={linkClass}>
                Prazos
              </Link>
              <Link to={`/o/${orgId}/stores/${s.id}/alerts`} className={linkClass}>
                Alertas
              </Link>
              <Link to={`/o/${orgId}/stores/${s.id}/api-keys`} className={linkClass}>
                Chaves de API
              </Link>
              <Link to={`/o/${orgId}/stores/${s.id}/rejected-events`} className={linkClass}>
                Eventos rejeitados
              </Link>
            </span>
          </li>
        ))}
      </ul>
      {canWrite && (
        <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-3">
          <label className="text-sm font-medium text-ink-soft">
            Nome
            <input name="name" required className={inputClass} />
          </label>
          <label className="text-sm font-medium text-ink-soft">
            Fuso horário
            <input name="timezone" required defaultValue="America/Sao_Paulo" className={inputClass} />
          </label>
          <button type="submit" className={smallButtonClass}>
            Criar loja
          </button>
          {error && (
            <p role="alert" className="w-full text-sm text-danger">
              {error}
            </p>
          )}
        </form>
      )}
    </section>
  );
}
