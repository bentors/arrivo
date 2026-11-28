import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api/client";

/** Logs out; on failure `failed` is true so the caller can show a message. */
export function useLogout() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [failed, setFailed] = useState(false);

  async function logout() {
    const res = await api.POST("/api/auth/logout/").catch(() => undefined);
    if (!res?.response.ok) {
      setFailed(true);
      return;
    }
    setFailed(false);
    queryClient.setQueryData(["me"], null);
    queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
    navigate("/login");
  }

  return { logout, failed };
}
