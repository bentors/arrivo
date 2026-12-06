import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { Bar, BarChart, Cell, ResponsiveContainer, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import { slaStageLabels } from "../layout/labels";

const h2 = "text-xl font-bold font-stretch-semi-expanded text-ink";
const section = "space-y-4 border-t border-line pt-7";
const countLink = "font-bold underline decoration-4 underline-offset-4 hover:no-underline";
// Recharts draws SVG: Tailwind classes do not reach fills, so theme CSS variables.
const BAR = "var(--color-accent)";
const BAR_LOW = "var(--color-chart-low)";

const ddmm = (weekStart: string) => `${weekStart.slice(8, 10)}/${weekStart.slice(5, 7)}`;

// null when the week has no finished clocks
const rate = (met: number, missed: number) =>
  met + missed === 0 ? null : Math.round((met / (met + missed)) * 100);

function duration(seconds: number | null) {
  if (seconds === null) return "—";
  if (seconds < 3600) return `${Math.max(1, Math.round(seconds / 60))} min`;
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  return d > 0 ? `${d} d ${h} h` : `${h} h`;
}

export function OverviewPage() {
  const { orgId = "", storeId = "" } = useParams();
  const overview = useQuery({
    queryKey: ["overview", orgId, storeId],
    queryFn: async () => {
      const { data } = await api.GET("/api/orgs/{org_id}/stores/{store_id}/overview/", {
        params: { path: { org_id: orgId, store_id: storeId } },
      });
      if (!data) throw new Error("overview failed");
      return data;
    },
  });
  const base = `/o/${orgId}/stores/${storeId}`;
  const o = overview.data;
  const weeks = (o?.weekly ?? []).map((w) => ({
    key: w.week_start,
    label: ddmm(w.week_start),
    rate: rate(w.met, w.missed),
  }));

  // "2 pedidos estão atrasados" / "1 pedido está em risco"; the noun only on the first phrase
  const phrase = (n: number, state: string, noun: boolean) =>
    `${n}${noun ? (n === 1 ? " pedido" : " pedidos") : ""} ${n === 1 ? "está" : "estão"} ${state}`;

  return (
    <section className="space-y-7">
      {overview.isPending && <p className="text-sm text-muted">Carregando…</p>}
      {overview.isError && (
        <p role="alert" className="text-sm text-danger">
          Não foi possível carregar a visão geral.
        </p>
      )}
      {o && (
        <>
          <header className="space-y-2">
            <h1 className="text-3xl font-bold font-stretch-semi-expanded tracking-tight text-ink">
              {o.late + o.at_risk === 0 ? (
                "Agora, nenhum pedido está atrasado ou em risco."
              ) : (
                <>
                  {"Agora, "}
                  {o.late > 0 && (
                    <Link to={`${base}/orders?sla_status=breached`} className={`${countLink} text-breached`}>
                      {phrase(o.late, "atrasado" + (o.late === 1 ? "" : "s"), true)}
                    </Link>
                  )}
                  {o.late > 0 && o.at_risk > 0 && " e "}
                  {o.at_risk > 0 && (
                    <Link to={`${base}/orders?sla_status=at_risk`} className={`${countLink} text-at-risk`}>
                      {phrase(o.at_risk, "em risco", o.late === 0)}
                    </Link>
                  )}
                  .
                </>
              )}
            </h1>
            <p className="text-sm text-muted">Os prazos são recalculados a cada 15 minutos.</p>
          </header>

          <div className={section}>
            <h2 className={h2}>Prazos cumpridos por semana</h2>
            <div aria-hidden="true" className="h-56 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={weeks} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
                  <XAxis dataKey="label" tick={{ fontSize: 12, fill: "var(--color-muted)" }} />
                  <YAxis
                    domain={[0, 100]}
                    ticks={[0, 50, 100]}
                    tickFormatter={(v) => `${v}%`}
                    tick={{ fontSize: 12, fill: "var(--color-muted)" }}
                    width={40}
                  />
                  <Bar dataKey="rate" isAnimationActive={false}>
                    {weeks.map((w) => (
                      <Cell key={w.key} fill={w.rate !== null && w.rate < 80 ? BAR_LOW : BAR} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
            <table aria-label="Prazos cumpridos por semana" className="sr-only">
              <thead>
                <tr>
                  <th>Semana</th>
                  <th>Cumpridos</th>
                </tr>
              </thead>
              <tbody>
                {weeks.map((w) => (
                  <tr key={w.key}>
                    <td>{w.label}</td>
                    <td>{w.rate === null ? "—" : `${w.rate}%`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className={`${section} grid gap-7 md:grid-cols-2`}>
            <div className="space-y-4">
              <h2 className={h2}>Tempo médio por etapa</h2>
              <dl className="space-y-3">
                {(["handling", "transit"] as const).map((stage) => (
                  <div key={stage}>
                    <dt className="text-sm text-muted">{slaStageLabels[stage]}</dt>
                    <dd className="text-2xl font-bold text-ink">{duration(o.stage_avg_seconds[stage])}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <div className="space-y-4">
              <h2 className={h2}>Eventos rejeitados</h2>
              <p className="text-sm text-ink-soft">
                {o.rejected_last_7d === 1
                  ? "1 evento não pôde ser lido nos últimos 7 dias."
                  : `${o.rejected_last_7d} eventos não puderam ser lidos nos últimos 7 dias.`}
              </p>
              <Link to={`${base}/rejected-events`} className="text-sm text-accent hover:underline">
                Ver eventos rejeitados
              </Link>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
