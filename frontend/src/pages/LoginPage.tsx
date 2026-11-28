import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { api } from "../api/client";
import { HealthStatus } from "../components/HealthStatus";
import { AuthCard, buttonClass, inputClass, linkClass } from "./AuthCard";

export function LoginPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const { data, response } = await api.POST("/api/auth/login/", {
        body: { email: String(form.get("email")), password: String(form.get("password")) },
      });
      if (data) {
        queryClient.setQueryData(["me"], data);
        navigate("/");
      } else if (response.status === 429) {
        setError("Muitas tentativas. Aguarde um minuto.");
      } else if (response.status === 400) {
        setError("E-mail ou senha inválidos.");
      } else {
        setError("Não foi possível entrar. Tente novamente.");
      }
    } catch {
      setError("Não foi possível entrar. Tente novamente.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Entrar no Arrivo" footer={<HealthStatus />}>
      <form onSubmit={onSubmit} className="space-y-4">
        <label className="block text-sm font-medium text-neutral-700">
          E-mail
          <input name="email" type="email" autoComplete="email" required className={inputClass} />
        </label>
        <label className="block text-sm font-medium text-neutral-700">
          Senha
          <input
            name="password"
            type="password"
            autoComplete="current-password"
            required
            className={inputClass}
          />
        </label>
        {error && (
          <p role="alert" className="text-sm text-red-600">
            {error}
          </p>
        )}
        <button type="submit" disabled={busy} className={buttonClass}>
          Entrar
        </button>
        <p className="text-center text-sm">
          <Link to="/forgot-password" className={linkClass}>
            Esqueci minha senha
          </Link>
        </p>
      </form>
    </AuthCard>
  );
}
