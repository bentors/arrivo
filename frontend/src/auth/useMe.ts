import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { components } from "../api/schema";

export type Me = components["schemas"]["Me"];

/** The signed-in user, or null when anonymous (403). */
export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: async (): Promise<Me | null> => {
      const { data, response } = await api.GET("/api/auth/me/");
      if (response.status === 403) return null;
      if (!data) throw new Error(`me failed: ${response.status}`);
      return data;
    },
    retry: false,
  });
}
