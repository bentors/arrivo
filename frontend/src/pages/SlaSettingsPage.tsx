import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useParams } from "react-router";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { canWrite as roleCanWrite, useRole } from "../auth/useRole";
import { dangerButtonClass, smallButtonClass } from "../layout/ui";
import { inputClass } from "./AuthCard";

type DayOff = components["schemas"]["StoreDayOff"];

const formatDay = (day: string) =>
  new Date(`${day}T00:00:00Z`).toLocaleDateString("pt-BR", { timeZone: "UTC" });

export function SlaSettingsPage() {
  const { orgId = "", storeId = "" } = useParams();
  const canWrite = roleCanWrite(useRole(orgId));
  const queryClient = useQueryClient();
  const path = { org_id: orgId, store_id: storeId };
  const policyKey = ["sla-policy", orgId, storeId];
  const daysKey = ["days-off", orgId, storeId];
  const policy = useQuery({
    queryKey: policyKey,
    queryFn: async () => {
      const { data } = await api.GET("/api/orgs/{org_id}/stores/{store_id}/sla-policy/", {
        params: { path },
      });
      if (!data) throw new Error("policy failed");
      return data;
    },
  });
  const days = useQuery({
    queryKey: daysKey,
    queryFn: async () => {
      const { data } = await api.GET("/api/orgs/{org_id}/stores/{store_id}/days-off/", {
        params: { path },
      });
      if (!data) throw new Error("days failed");
      return data;
    },
  });
  const [policyMsg, setPolicyMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [dayError, setDayError] = useState<string | null>(null);

  async function onSave(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    setPolicyMsg(null);
    try {
      const { response } = await api.PUT("/api/orgs/{org_id}/stores/{store_id}/sla-policy/", {
        params: { path },
        body: { handling: Number(fd.get("handling")), transit: Number(fd.get("transit")) },
      });
      if (response.ok) setPolicyMsg({ ok: true, text: "Prazos salvos." });
      else
        setPolicyMsg({
          ok: false,
          text:
            response.status === 400
              ? "Use um número de 1 a 60."
              : "Não foi possível salvar os prazos. Tente novamente.",
        });
      await queryClient.invalidateQueries({ queryKey: policyKey });
    } catch {
      setPolicyMsg({ ok: false, text: "Não foi possível salvar os prazos. Tente novamente." });
    }
  }

  async function onAdd(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const fd = new FormData(form);
    setDayError(null);
    try {
      const { response, error } = await api.POST("/api/orgs/{org_id}/stores/{store_id}/days-off/", {
        params: { path },
        // The generated type includes the readonly id; cast.
        body: { day: String(fd.get("day")), reason: String(fd.get("reason")) } as DayOff,
      });
      if (response.ok) form.reset();
      else
        setDayError(
          response.status !== 400
            ? "Não foi possível adicionar o dia. Tente novamente."
            : (error as { day?: unknown[] } | undefined)?.day?.[0] === "duplicate"
              ? "Esta data já está cadastrada."
              : "Dados inválidos. Confira a data e o motivo.",
        );
      await queryClient.invalidateQueries({ queryKey: daysKey });
    } catch {
      setDayError("Não foi possível adicionar o dia. Tente novamente.");
    }
  }

  async function onRemove(id: number) {
    setDayError(null);
    try {
      const { response } = await api.DELETE(
        "/api/orgs/{org_id}/stores/{store_id}/days-off/{id}/",
        { params: { path: { ...path, id } } },
      );
      if (!response.ok) setDayError("Não foi possível remover o dia. Tente novamente.");
      await queryClient.invalidateQueries({ queryKey: daysKey });
    } catch {
      setDayError("Não foi possível remover o dia. Tente novamente.");
    }
  }

  return (
    <section className="space-y-8">
      <h1 className="text-3xl font-bold font-stretch-semi-expanded tracking-tight text-ink">Prazos</h1>
      {(policy.isPending || days.isPending) && <p className="text-sm text-muted">Carregando…</p>}
      {(policy.isError || days.isError) && (
        <p role="alert" className="text-sm text-danger">
          Não foi possível carregar os prazos.
        </p>
      )}

      {policy.data && (
        <div className="space-y-3">
          <h2 className="text-xl font-bold font-stretch-semi-expanded text-ink">Prazos por etapa</h2>
          <form
            key={`${policy.data.handling}-${policy.data.transit}`}
            onSubmit={onSave}
            className="flex flex-wrap items-end gap-3"
          >
            <label className="text-sm font-medium text-ink-soft">
              Preparação (dias úteis)
              <input
                name="handling"
                type="number"
                min={1}
                max={60}
                required
                disabled={!canWrite}
                defaultValue={policy.data.handling}
                className={inputClass}
              />
            </label>
            <label className="text-sm font-medium text-ink-soft">
              Transporte (dias úteis)
              <input
                name="transit"
                type="number"
                min={1}
                max={60}
                required
                disabled={!canWrite}
                defaultValue={policy.data.transit}
                className={inputClass}
              />
            </label>
            {canWrite && (
              <button type="submit" className={smallButtonClass}>
                Salvar
              </button>
            )}
            {policyMsg &&
              (policyMsg.ok ? (
                <p role="status" className="w-full text-sm text-ok">{policyMsg.text}</p>
              ) : (
                <p role="alert" className="w-full text-sm text-danger">
                  {policyMsg.text}
                </p>
              ))}
          </form>
        </div>
      )}

      {days.data && (
        <div className="space-y-3">
          <h2 className="text-xl font-bold font-stretch-semi-expanded text-ink">Dias sem expediente</h2>
          {days.data.length === 0 && (
            <p className="text-sm text-muted">Nenhum dia cadastrado.</p>
          )}
          <ul className="divide-y divide-line rounded-lg border border-line bg-white">
            {days.data.map((d) => (
              <li key={d.id} className="flex items-center justify-between px-4 py-3 text-sm">
                <span>
                  <span className="font-medium text-ink">{formatDay(d.day)}</span>{" "}
                  <span className="text-muted">{d.reason}</span>
                </span>
                {canWrite && (
                  <button
                    type="button"
                    aria-label={`Remover ${formatDay(d.day)}`}
                    onClick={() => onRemove(d.id)}
                    className={dangerButtonClass}
                  >
                    Remover
                  </button>
                )}
              </li>
            ))}
          </ul>
          {canWrite && (
            <form onSubmit={onAdd} className="flex flex-wrap items-end gap-3">
              <label className="text-sm font-medium text-ink-soft">
                Data
                <input name="day" type="date" required className={inputClass} />
              </label>
              <label className="text-sm font-medium text-ink-soft">
                Motivo
                <input name="reason" maxLength={120} className={inputClass} />
              </label>
              <button type="submit" className={smallButtonClass}>
                Adicionar
              </button>
            </form>
          )}
          {dayError && (
            <p role="alert" className="text-sm text-danger">
              {dayError}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
