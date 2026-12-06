import { Navigate, Outlet } from "react-router";
import { useMe } from "./useMe";

export function RequireAuth() {
  const { data: me, isPending } = useMe();
  if (isPending) return <p className="p-8 text-sm text-muted">Carregando…</p>;
  return me ? <Outlet /> : <Navigate to="/login" replace />;
}
