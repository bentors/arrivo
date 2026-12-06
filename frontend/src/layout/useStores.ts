import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

export function useStores(orgId: string, enabled = true) {
  return useQuery({
    queryKey: ["stores", orgId],
    enabled,
    queryFn: async () => {
      const { data } = await api.GET("/api/orgs/{org_id}/stores/", {
        params: { path: { org_id: orgId } },
      });
      if (!data) throw new Error("stores failed");
      return data;
    },
  });
}

export const useStore = (orgId: string, storeId: string) =>
  useStores(orgId).data?.find((s) => s.id === storeId);
