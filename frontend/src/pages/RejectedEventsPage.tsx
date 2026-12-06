import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useParams, useSearchParams } from "react-router";
import { api } from "../api/client";
import { Pager } from "../components/Pager";
import { formatDateTime } from "../layout/format";
import { useStore } from "../layout/useStores";

export function RejectedEventsPage() {
  const { orgId = "", storeId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const store = useStore(orgId, storeId);
  const page = Math.max(1, Number(params.get("page")) || 1);
  const events = useQuery({
    queryKey: ["rejected-events", orgId, storeId, page],
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data, response } = await api.GET("/api/orgs/{org_id}/stores/{store_id}/rejected-events/", {
        params: { path: { org_id: orgId, store_id: storeId }, query: { page } },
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
      if (!data) throw new Error("rejected events failed");
      return data;
    },
  });

  return (
    <section className="space-y-6">
      <h1 className="text-3xl font-bold font-stretch-semi-expanded tracking-tight text-ink">Eventos rejeitados</h1>
      {events.isPending && <p className="text-sm text-muted">Carregando…</p>}
      {events.isError && (
        <p role="alert" className="text-sm text-danger">
          Não foi possível carregar os eventos rejeitados.
        </p>
      )}
      {events.data?.results.length === 0 && (
        <p className="text-sm text-muted">Nenhum evento rejeitado.</p>
      )}
      {!!events.data?.results.length && (
        <div className="overflow-x-auto rounded-lg border border-line bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-muted">
              <tr>
                <th className="px-4 py-2 font-medium">Evento</th>
                <th className="px-4 py-2 font-medium">Tipo</th>
                <th className="px-4 py-2 font-medium">Motivo</th>
                <th className="px-4 py-2 font-medium">Recebido em</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {events.data.results.map((e) => (
                <tr key={e.id}>
                  <td className="px-4 py-2 font-mono text-ink">{e.external_event_id}</td>
                  <td className="px-4 py-2 text-ink-soft">{e.event_type || "—"}</td>
                  <td className="px-4 py-2 text-ink-soft">{e.error}</td>
                  <td className="px-4 py-2 text-ink-soft">
                    {store ? formatDateTime(e.received_at, store.timezone) : "…"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {events.data && (
        <Pager
          page={page}
          count={events.data.count}
          onPage={(p) => setParams({ page: String(p) })}
        />
      )}
    </section>
  );
}
