import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router";
import { api } from "../api/client";

export function RejectedEventsPage() {
  const { orgId = "", storeId = "" } = useParams();
  const events = useQuery({
    queryKey: ["rejected-events", orgId, storeId],
    queryFn: async () => {
      const { data } = await api.GET("/api/orgs/{org_id}/stores/{store_id}/rejected-events/", {
        params: { path: { org_id: orgId, store_id: storeId } },
      });
      if (!data) throw new Error("rejected events failed");
      return data;
    },
  });

  return (
    <section className="space-y-6">
      <h1 className="text-xl font-semibold text-neutral-900">Eventos rejeitados</h1>
      {events.isPending && <p className="text-sm text-neutral-500">Carregando…</p>}
      {events.isError && (
        <p role="alert" className="text-sm text-red-600">
          Não foi possível carregar os eventos rejeitados.
        </p>
      )}
      {events.data?.length === 0 && (
        <p className="text-sm text-neutral-600">Nenhum evento rejeitado.</p>
      )}
      {!!events.data?.length && (
        <div className="overflow-x-auto rounded-lg border border-neutral-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-neutral-200 text-neutral-500">
              <tr>
                <th className="px-4 py-2 font-medium">Evento</th>
                <th className="px-4 py-2 font-medium">Tipo</th>
                <th className="px-4 py-2 font-medium">Motivo</th>
                <th className="px-4 py-2 font-medium">Recebido em</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-neutral-200">
              {events.data.map((e) => (
                <tr key={e.id}>
                  <td className="px-4 py-2 font-mono text-neutral-900">{e.external_event_id}</td>
                  <td className="px-4 py-2 text-neutral-700">{e.event_type || "—"}</td>
                  <td className="px-4 py-2 text-neutral-700">{e.error}</td>
                  <td className="px-4 py-2 text-neutral-700">
                    {new Date(e.received_at).toLocaleString("pt-BR")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
