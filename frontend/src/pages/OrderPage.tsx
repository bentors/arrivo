import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { api } from "../api/client";
import { formatDateTime } from "../layout/format";
import { clockStatusLabels, eventTypeLabels, orderStageLabels, slaStageLabels } from "../layout/labels";
import { statusBadgeClass } from "../layout/ui";
import { useStore } from "../layout/useStores";

const h2 = "text-xl font-bold font-stretch-semi-expanded text-ink";

export function OrderPage() {
  const { orgId = "", storeId = "", orderId = "" } = useParams();
  const store = useStore(orgId, storeId);
  const order = useQuery({
    queryKey: ["order", orgId, storeId, orderId],
    queryFn: async () => {
      const { data, response } = await api.GET("/api/orgs/{org_id}/stores/{store_id}/orders/{id}/", {
        params: { path: { org_id: orgId, store_id: storeId, id: Number(orderId) } },
      });
      if (response.status === 404) return null;
      if (!data) throw new Error("order failed");
      return data;
    },
  });
  // Never fall back to a hard-coded timezone: show "…" until the store loads.
  const time = (iso: string) => (store ? formatDateTime(iso, store.timezone) : "…");

  return (
    <section className="space-y-6">
      <Link to={`/o/${orgId}/stores/${storeId}/orders`} className="text-sm text-accent hover:underline">
        Pedidos
      </Link>
      {order.isPending && <p className="text-sm text-muted">Carregando…</p>}
      {order.isError && (
        <p role="alert" className="text-sm text-danger">
          Não foi possível carregar o pedido.
        </p>
      )}
      {order.data === null && <p className="text-sm text-muted">Pedido não encontrado.</p>}
      {order.data && (
        <>
          <header className="space-y-1">
            <h1 className="text-3xl font-bold font-stretch-semi-expanded tracking-tight text-ink">
              {order.data.external_id}
            </h1>
            <p className="text-sm text-ink-soft">
              {orderStageLabels[order.data.current_stage]}
              {order.data.tracking_code && (
                <>
                  {" · Rastreio "}
                  <span className="font-mono">{order.data.tracking_code}</span>
                </>
              )}
            </p>
          </header>
          <div className="space-y-3">
            <h2 className={h2}>Linha do tempo</h2>
            <ol className="space-y-2 border-l border-line-strong pl-4">
              {order.data.events.map((e, i) => (
                <li key={i} className="text-sm">
                  <span className="text-ink">{eventTypeLabels[e.type]}</span>
                  <span className="ml-2 text-ink-soft">{time(e.occurred_at)}</span>
                </li>
              ))}
            </ol>
          </div>
          <div className="space-y-3">
            <h2 className={h2}>Prazos por etapa</h2>
            <div className="overflow-x-auto rounded-lg border border-line bg-white">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-line text-muted">
                  <tr>
                    <th className="px-4 py-2 font-medium">Etapa</th>
                    <th className="px-4 py-2 font-medium">Prazo</th>
                    <th className="px-4 py-2 font-medium">Início</th>
                    <th className="px-4 py-2 font-medium">Vence em</th>
                    <th className="px-4 py-2 font-medium">Concluído em</th>
                    <th className="px-4 py-2 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {order.data.clocks.map((c) => (
                    <tr key={c.stage}>
                      <td className="px-4 py-2 text-ink">{slaStageLabels[c.stage]}</td>
                      <td className="px-4 py-2 text-ink-soft">
                        {c.target_business_days === 1 ? "1 dia útil" : `${c.target_business_days} dias úteis`}
                      </td>
                      <td className="px-4 py-2 text-ink-soft">{time(c.started_at)}</td>
                      <td className="px-4 py-2 text-ink-soft">{time(c.due_at)}</td>
                      <td className="px-4 py-2 text-ink-soft">{c.finished_at ? time(c.finished_at) : "—"}</td>
                      <td className="px-4 py-2">
                        <span className={statusBadgeClass(c.status)}>{clockStatusLabels[c.status]}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
