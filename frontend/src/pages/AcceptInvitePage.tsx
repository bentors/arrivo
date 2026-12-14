import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "../api/client";
import type { components } from "../api/schema";
import { useMe } from "../auth/useMe";
import { roleLabels } from "../layout/ui";
import { AuthCard, buttonClass, inputClass } from "./AuthCard";

const EXPIRED = "Este convite expirou ou já foi usado.";
const EMAIL_TAKEN = "Email already registered. Log in first.";
const EXISTING_ACCOUNT = "Este e-mail já tem conta. Entre primeiro e abra o convite de novo.";
const NOT_FOUND = "Convite não encontrado.";

type Lookup = { invite: components["schemas"]["InviteLookupResponse"] } | { error: string };

export function AcceptInvitePage() {
  const { token = "" } = useParams();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { data: me, isPending: mePending } = useMe();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const lookup = useQuery({
    queryKey: ["invite", token],
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    queryFn: async (): Promise<Lookup> => {
      const { data, response } = await api.POST("/api/invites/lookup/", { body: { token } });
      if (data) return { invite: data };
      if (response.status === 410) return { error: EXPIRED };
      if (response.status === 404) return { error: NOT_FOUND };
      throw new Error(`lookup failed: ${response.status}`);
    },
  });

  if (lookup.isPending || mePending) {
    return (
      <AuthCard title="Convite">
        <p className="text-sm text-muted">Carregando…</p>
      </AuthCard>
    );
  }
  const failure = (message: string) => (
    <AuthCard title="Convite">
      <p role="alert" className="text-sm text-danger">
        {message}
      </p>
    </AuthCard>
  );
  if (lookup.isError) return failure("Não foi possível carregar o convite.");
  if ("error" in lookup.data) return failure(lookup.data.error);

  const { invite } = lookup.data;
  const newOrg = invite.organization_name === null;
  const needsCredentials = !me;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    const body: components["schemas"]["InviteAccept"] = { token };
    if (needsCredentials) {
      body.email = String(fd.get("email"));
      body.password = String(fd.get("password"));
    }
    if (newOrg) body.organization_name = String(fd.get("organization_name"));
    setBusy(true);
    setError(null);
    try {
      const { data, error: errBody, response } = await api.POST("/api/invites/accept/", { body });
      if (data) {
        // The new session may belong to another user: drop per-user caches.
        queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
        queryClient.setQueryData(["me"], data);
        navigate("/");
      } else if (response.status === 410) {
        setError(EXPIRED);
      } else if (response.status === 404) {
        setError(NOT_FOUND);
      } else if (response.status === 409) {
        setError("Você já participa desta organização.");
      } else if (response.status === 403) {
        setError("Contas de demonstração não podem aceitar convites.");
      } else if (response.status === 400) {
        setError(
          (errBody as { detail?: unknown } | undefined)?.detail === EMAIL_TAKEN
            ? EXISTING_ACCOUNT
            : "Dados inválidos. Confira os campos e a força da senha.",
        );
      } else {
        setError("Não foi possível aceitar o convite. Tente novamente.");
      }
    } catch {
      setError("Não foi possível aceitar o convite. Tente novamente.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Convite">
      <form onSubmit={onSubmit} className="space-y-4">
        <p className="text-sm text-ink-soft">
          {newOrg
            ? "Crie sua organização no Arrivo."
            : `Convite para ${invite.organization_name} como ${roleLabels[invite.role]}`}
        </p>
        {needsCredentials && (
          <>
            <label className="block text-sm font-medium text-ink-soft">
              E-mail
              <input name="email" type="email" autoComplete="email" required className={inputClass} />
            </label>
            <label className="block text-sm font-medium text-ink-soft">
              Senha
              <input
                name="password"
                type="password"
                autoComplete="new-password"
                required
                className={inputClass}
              />
            </label>
          </>
        )}
        {newOrg && (
          <label className="block text-sm font-medium text-ink-soft">
            Nome da organização
            <input name="organization_name" required className={inputClass} />
          </label>
        )}
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
            {error === EXISTING_ACCOUNT && (
              <>
                {" "}
                <Link to="/login" className="underline">
                  Entrar
                </Link>
              </>
            )}
          </p>
        )}
        <button type="submit" disabled={busy} className={buttonClass}>
          {needsCredentials ? "Criar conta e aceitar" : "Aceitar convite"}
        </button>
      </form>
    </AuthCard>
  );
}
