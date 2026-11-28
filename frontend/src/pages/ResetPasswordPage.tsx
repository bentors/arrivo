import { useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { api } from "../api/client";
import { AuthCard, buttonClass, inputClass, linkClass } from "./AuthCard";

export function ResetPasswordPage() {
  const { uid = "", token = "" } = useParams();
  const [state, setState] = useState<"idle" | "done" | "error">("idle");

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const new_password = String(new FormData(e.currentTarget).get("password"));
    try {
      const { response } = await api.POST("/api/auth/password-reset/confirm/", {
        body: { uid, token, new_password },
      });
      setState(response.status === 204 ? "done" : "error");
    } catch {
      setState("error");
    }
  }

  return (
    <AuthCard title="Nova senha">
      {state === "done" ? (
        <p className="text-sm text-neutral-700">
          Senha alterada.{" "}
          <Link to="/login" className={linkClass}>
            Ir para o login
          </Link>
        </p>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <label className="block text-sm font-medium text-neutral-700">
            Nova senha
            <input
              name="password"
              type="password"
              autoComplete="new-password"
              required
              className={inputClass}
            />
          </label>
          {state === "error" && (
            <p role="alert" className="text-sm text-red-600">
              Link inválido ou expirado, ou senha fraca.
            </p>
          )}
          <button type="submit" className={buttonClass}>
            Alterar senha
          </button>
        </form>
      )}
    </AuthCard>
  );
}
