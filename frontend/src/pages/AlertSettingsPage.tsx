import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useParams } from "react-router";
import { api } from "../api/client";
import { canWrite as roleCanWrite, useRole } from "../auth/useRole";
import { smallButtonClass } from "../layout/ui";
import { inputClass } from "./AuthCard";

const GENERIC_ERROR = "Não foi possível salvar os alertas. Tente novamente.";

// DRF nests errors ({"recipients": {"0": ["msg"]}}); find the first message at any depth.
const firstString = (v: unknown): string | undefined =>
  typeof v === "string"
    ? v
    : v && typeof v === "object"
      ? Object.values(v).map(firstString).find(Boolean)
      : undefined;

export function AlertSettingsPage() {
  const { orgId = "", storeId = "" } = useParams();
  const canWrite = roleCanWrite(useRole(orgId));
  const queryClient = useQueryClient();
  const path = { org_id: orgId, store_id: storeId };
  const key = ["alert-settings", orgId, storeId];
  const settings = useQuery({
    queryKey: key,
    queryFn: async () => {
      const { data } = await api.GET("/api/orgs/{org_id}/stores/{store_id}/alert-settings/", {
        params: { path },
      });
      if (!data) throw new Error("alert settings failed");
      return data;
    },
  });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function onSave(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    setMsg(null);
    try {
      const { response, error } = await api.PUT(
        "/api/orgs/{org_id}/stores/{store_id}/alert-settings/",
        {
          params: { path },
          body: {
            recipients: String(fd.get("recipients")).split(/[\s,;]+/).filter(Boolean),
            notify_at_risk: fd.get("notify_at_risk") !== null,
            notify_breached: fd.get("notify_breached") !== null,
          },
        },
      );
      if (response.ok) setMsg({ ok: true, text: "Alertas salvos." });
      else {
        const first = firstString(error);
        setMsg({
          ok: false,
          text: response.status === 400 && first ? String(first) : GENERIC_ERROR,
        });
      }
      await queryClient.invalidateQueries({ queryKey: key });
    } catch {
      setMsg({ ok: false, text: GENERIC_ERROR });
    }
  }

  const d = settings.data;
  return (
    <section className="space-y-4">
      <h1 className="text-xl font-semibold text-neutral-900">Alertas</h1>
      {settings.isPending && <p className="text-sm text-neutral-500">Carregando…</p>}
      {settings.isError && (
        <p role="alert" className="text-sm text-red-600">
          Não foi possível carregar os alertas.
        </p>
      )}
      {d && (
        <form
          key={JSON.stringify(d)}
          onSubmit={onSave}
          className="max-w-md space-y-3"
        >
          <label className="block text-sm font-medium text-neutral-700">
            Destinatários (um por linha ou separados por vírgula)
            <textarea
              name="recipients"
              rows={4}
              aria-describedby="recipients-hint"
              disabled={!canWrite}
              defaultValue={d.recipients.join("\n")}
              className={inputClass}
            />
          </label>
          <p id="recipients-hint" className="text-sm text-neutral-500">Sem destinatários, nenhum email é enviado.</p>
          <label className="flex items-center gap-2 text-sm text-neutral-700">
            <input
              type="checkbox"
              name="notify_at_risk"
              disabled={!canWrite}
              defaultChecked={d.notify_at_risk}
            />
            Avisar quando um pedido ficar em risco
          </label>
          <label className="flex items-center gap-2 text-sm text-neutral-700">
            <input
              type="checkbox"
              name="notify_breached"
              disabled={!canWrite}
              defaultChecked={d.notify_breached}
            />
            Avisar quando um pedido atrasar
          </label>
          {canWrite && (
            <button type="submit" className={smallButtonClass}>
              Salvar
            </button>
          )}
          {msg &&
            (msg.ok ? (
              <p role="status" className="text-sm text-green-700">{msg.text}</p>
            ) : (
              <p role="alert" className="text-sm text-red-600">
                {msg.text}
              </p>
            ))}
        </form>
      )}
    </section>
  );
}
