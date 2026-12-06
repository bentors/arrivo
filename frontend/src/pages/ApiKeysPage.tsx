import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useParams } from "react-router";
import { api } from "../api/client";
import { canWrite as roleCanWrite, useRole } from "../auth/useRole";
import { dangerButtonClass, smallButtonClass } from "../layout/ui";
import { inputClass } from "./AuthCard";

const MAX_ACTIVE = 2;
const LIMIT_HINT = "Máximo de 2 chaves ativas. Revogue uma para criar outra.";

// Keyed by store so a one-time secret never carries over to another store.
export function ApiKeysPage() {
  const { storeId } = useParams();
  return <StoreApiKeys key={storeId} />;
}

function StoreApiKeys() {
  const { orgId = "", storeId = "" } = useParams();
  const canWrite = roleCanWrite(useRole(orgId));
  const queryClient = useQueryClient();
  const [secret, setSecret] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const path = { org_id: orgId, store_id: storeId };
  const queryKey = ["api-keys", orgId, storeId];
  const keys = useQuery({
    queryKey,
    queryFn: async () => {
      const { data } = await api.GET("/api/orgs/{org_id}/stores/{store_id}/api-keys/", {
        params: { path },
      });
      if (!data) throw new Error("keys failed");
      return data;
    },
  });
  const full = (keys.data?.filter((k) => !k.revoked_at).length ?? 0) >= MAX_ACTIVE;

  async function onCreate(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const label = String(new FormData(form).get("label"));
    setError(null);
    try {
      const { data, response } = await api.POST("/api/orgs/{org_id}/stores/{store_id}/api-keys/", {
        params: { path },
        body: { label },
      });
      if (data) {
        form.reset();
        setSecret(data.secret);
      } else if (response.status === 409) {
        setError(LIMIT_HINT);
      } else {
        setError("Não foi possível criar a chave. Tente novamente.");
      }
      await queryClient.invalidateQueries({ queryKey });
    } catch {
      setError("Não foi possível criar a chave. Tente novamente.");
    }
  }

  async function onRevoke(id: string) {
    if (!confirm("Revogar esta chave? Ela deixará de funcionar imediatamente.")) return;
    setError(null);
    try {
      const { response } = await api.POST(
        "/api/orgs/{org_id}/stores/{store_id}/api-keys/{id}/revoke/",
        { params: { path: { ...path, id } } },
      );
      if (!response.ok) setError("Não foi possível revogar a chave. Tente novamente.");
      await queryClient.invalidateQueries({ queryKey });
    } catch {
      setError("Não foi possível revogar a chave. Tente novamente.");
    }
  }

  return (
    <section className="space-y-6">
      <h1 className="text-3xl font-bold font-stretch-semi-expanded tracking-tight text-ink">Chaves de API</h1>
      {secret && (
        <div className="space-y-2 rounded-lg border border-warn-line bg-warn-soft p-4 text-sm">
          <p className="font-medium text-warn">
            Copie agora: este segredo não será exibido novamente.
          </p>
          <code className="block break-all rounded bg-white p-2 text-ink">{secret}</code>
          <button type="button" onClick={() => setSecret(null)} className={smallButtonClass}>
            Entendi
          </button>
        </div>
      )}
      {keys.isPending && <p className="text-sm text-muted">Carregando…</p>}
      {keys.isError && (
        <p role="alert" className="text-sm text-danger">
          Não foi possível carregar as chaves.
        </p>
      )}
      <ul className="divide-y divide-line rounded-lg border border-line bg-white">
        {keys.data?.map((k) => (
          <li key={k.id} className="flex items-center justify-between px-4 py-3 text-sm">
            <span>
              <span className="font-medium text-ink">{k.label || "(sem rótulo)"}</span>{" "}
              <span className="font-mono text-muted">{k.key_id}</span>
              <span className="block text-xs text-muted">
                {k.revoked_at
                  ? "Revogada"
                  : k.last_used_at
                    ? `Último uso: ${new Date(k.last_used_at).toLocaleString("pt-BR")}`
                    : "Nunca usada"}
              </span>
            </span>
            {canWrite && !k.revoked_at && (
              <button
                type="button"
                aria-label={`Revogar ${k.label || k.key_id}`}
                onClick={() => onRevoke(k.id)}
                className={dangerButtonClass}
              >
                Revogar
              </button>
            )}
          </li>
        ))}
      </ul>
      {canWrite && (
        <form onSubmit={onCreate} className="flex flex-wrap items-end gap-3">
          <label className="text-sm font-medium text-ink-soft">
            Rótulo
            <input name="label" maxLength={80} className={inputClass} />
          </label>
          <button type="submit" disabled={full} className={smallButtonClass}>
            Criar chave
          </button>
          {full && <p className="w-full text-sm text-muted">{LIMIT_HINT}</p>}
        </form>
      )}
      {error && !(error === LIMIT_HINT && full) && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
    </section>
  );
}
