import { useState, type FormEvent } from "react";
import { Navigate, useParams } from "react-router";
import { api } from "../api/client";
import { useMe } from "../auth/useMe";
import { useRole } from "../auth/useRole";
import { roleLabels, selectClass, smallButtonClass } from "../layout/ui";

export function InvitesPage() {
  const { orgId = "" } = useParams();
  const role = useRole(orgId);
  const { isPending } = useMe();
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (isPending) return null;
  if (role !== "owner") return <Navigate to={`/o/${orgId}/stores`} replace />;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const inviteRole = String(new FormData(e.currentTarget).get("role")) as keyof typeof roleLabels;
    setError(null);
    setUrl(null);
    try {
      const { data } = await api.POST("/api/orgs/{org_id}/invites/", {
        params: { path: { org_id: orgId } },
        body: { role: inviteRole },
      });
      if (data) setUrl(data.url);
      else setError("Não foi possível gerar o convite. Tente novamente.");
    } catch {
      setError("Não foi possível gerar o convite. Tente novamente.");
    }
  }

  return (
    <section className="space-y-6">
      <h1 className="text-3xl font-bold font-stretch-semi-expanded tracking-tight text-ink">Convites</h1>
      <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-3">
        <label className="text-sm font-medium text-ink-soft">
          Papel
          <select name="role" defaultValue="member" className={`${selectClass} mt-1 block`}>
            {Object.entries(roleLabels).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className={smallButtonClass}>
          Gerar convite
        </button>
      </form>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {url && (
        <div className="space-y-1 rounded-lg border border-line bg-white p-4 text-sm">
          <code className="block break-all text-ink">{url}</code>
          <p className="text-muted">Válido por 7 dias, uso único.</p>
        </div>
      )}
    </section>
  );
}
