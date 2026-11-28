import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

export function HealthStatus() {
  const { data, isPending } = useQuery({
    queryKey: ["health"],
    queryFn: async () => {
      const { data } = await api.GET("/api/health/");
      return data ?? null;
    },
  });

  if (isPending) return <p>Verificando API…</p>;
  // A 503 or network error leaves data undefined.
  return <p>{data?.status === "ok" ? "API online" : "API indisponível"}</p>;
}
