import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useParams, useSearchParams } from "react-router";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { Pager } from "../components/Pager";
import { formatDateTime } from "../layout/format";
import { clockStatusLabels, orderStageLabels } from "../layout/labels";
import { selectClass, statusBadgeClass } from "../layout/ui";
import { useStore } from "../layout/useStores";

type Stage = components["schemas"]["CurrentStageEnum"];
type Status = components["schemas"]["ClockStatusEnum"];

const fieldClass = "flex flex-col gap-1 text-[13px] text-muted";

export function OrdersPage() {
  const { orgId = "", storeId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const store = useStore(orgId, storeId);
  const page = Math.max(1, Number(params.get("page")) || 1);
  const rawStage = params.get("stage") ?? "";
  const stage = (Object.hasOwn(orderStageLabels, rawStage) ? rawStage : undefined) as Stage | undefined;
  const rawStatus = params.get("sla_status") ?? "";
  const slaStatus = (Object.hasOwn(clockStatusLabels, rawStatus) ? rawStatus : undefined) as Status | undefined;
  const placedFrom = params.get("placed_from") || undefined;
  const placedTo = params.get("placed_to") || undefined;

  const orders = useQuery({
    queryKey: ["orders", orgId, storeId, page, stage, slaStatus, placedFrom, placedTo],
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data, response } = await api.GET("/api/orgs/{org_id}/stores/{store_id}/orders/", {
        params: {
          path: { org_id: orgId, store_id: storeId },
          query: { page, stage, sla_status: slaStatus, placed_from: placedFrom, placed_to: placedTo },
        },
      });
      // An out-of-range page 404s: drop `page` so the list reloads at page 1.
      if (response.status === 404 && page > 1) {
        setParams(
          (prev) => {
            const next = new URLSearchParams(prev);
            next.delete("page");
            return next;
          },
          { replace: true },
        );
      }
      if (!data) throw new Error("orders failed");
      return data;
    },
  });

  // Changing a filter drops `page`; paging keeps the filters.
  const setParam = (key: string, value: string) =>
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      if (value) next.set(key, value);
      else next.delete(key);
      if (key !== "page") next.delete("page");
      return next;
    });

  return (
    <section className="space-y-6">
      <h1 className="text-3xl font-bold font-stretch-semi-expanded tracking-tight text-ink">Pedidos</h1>
      <div className="flex flex-wrap items-end gap-3">
        <label className={fieldClass}>
          Etapa
          <select value={stage ?? ""} onChange={(e) => setParam("stage", e.target.value)} className={selectClass}>
            <option value="">Todas</option>
            {Object.entries(orderStageLabels).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label className={fieldClass}>
          Status do SLA
          <select
            value={slaStatus ?? ""}
            onChange={(e) => setParam("sla_status", e.target.value)}
            className={selectClass}
          >
            <option value="">Todos</option>
            {Object.entries(clockStatusLabels).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label className={fieldClass}>
          De
          <input
            type="date"
            value={placedFrom ?? ""}
            onChange={(e) => setParam("placed_from", e.target.value)}
            className={selectClass}
          />
        </label>
        <label className={fieldClass}>
          Até
          <input
            type="date"
            value={placedTo ?? ""}
            onChange={(e) => setParam("placed_to", e.target.value)}
            className={selectClass}
          />
        </label>
      </div>
      {orders.isPending && <p className="text-sm text-muted">Carregando…</p>}
      {orders.isError && (
        <p role="alert" className="text-sm text-danger">
          Não foi possível carregar os pedidos.
        </p>
      )}
      {orders.data?.results.length === 0 && <p className="text-sm text-muted">Nenhum pedido.</p>}
      {!!orders.data?.results.length && (
        <div className="overflow-x-auto rounded-lg border border-line bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>
                <th className="px-4 py-2 font-medium">Pedido</th>
                <th className="px-4 py-2 font-medium">Criado em</th>
                <th className="px-4 py-2 font-medium">Etapa</th>
                <th className="px-4 py-2 font-medium">SLA</th>
                <th className="px-4 py-2 font-medium">Rastreio</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {orders.data.results.map((o) => (
                <tr key={o.id}>
                  <td className="px-4 py-2 font-mono">
                    <Link
                      to={`/o/${orgId}/stores/${storeId}/orders/${o.id}`}
                      className="text-accent hover:underline"
                    >
                      {o.external_id}
                    </Link>
                  </td>
                  <td className="px-4 py-2 text-ink-soft">
                    {store ? formatDateTime(o.placed_at, store.timezone) : "…"}
                  </td>
                  <td className="px-4 py-2 text-ink-soft">{orderStageLabels[o.current_stage]}</td>
                  <td className="px-4 py-2 text-ink-soft">
                    {o.sla_status ? (
                      <span className={statusBadgeClass(o.sla_status)}>{clockStatusLabels[o.sla_status]}</span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-4 py-2 font-mono text-ink-soft">{o.tracking_code ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {orders.data && (
        <Pager page={page} count={orders.data.count} onPage={(p) => setParam("page", String(p))} />
      )}
    </section>
  );
}
