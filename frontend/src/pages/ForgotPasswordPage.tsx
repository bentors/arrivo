import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { api } from "../api/client";
import { AuthCard, buttonClass, inputClass, linkClass } from "./AuthCard";

export function ForgotPasswordPage() {
  const [sent, setSent] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const email = String(new FormData(e.currentTarget).get("email"));
    // The backend never reveals whether the address exists; neither do we.
    await api.POST("/api/auth/password-reset/", { body: { email } }).catch(() => undefined);
    setSent(true);
  }

  return (
    <AuthCard title="Recuperar senha">
      {sent ? (
        <p className="text-sm text-neutral-700">
          Se o e-mail estiver cadastrado, enviaremos um link.
        </p>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <label className="block text-sm font-medium text-neutral-700">
            E-mail
            <input name="email" type="email" autoComplete="email" required className={inputClass} />
          </label>
          <button type="submit" className={buttonClass}>
            Enviar link
          </button>
        </form>
      )}
      <p className="mt-4 text-center text-sm">
        <Link to="/login" className={linkClass}>
          Voltar ao login
        </Link>
      </p>
    </AuthCard>
  );
}
