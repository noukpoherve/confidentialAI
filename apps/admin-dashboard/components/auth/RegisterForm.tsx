"use client";

import { useId, useState } from "react";
import { useRouter } from "next/navigation";
import { registerUser } from "../../lib/api";
import { setAuth } from "../../lib/auth-client";
import { AuthError, AuthField } from "./AuthField";

interface Labels {
  email: string;
  password: string;
  submit: string;
}

export function RegisterForm({ locale, labels }: { locale: string; labels: Labels }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const router = useRouter();
  const errorId = useId();

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const { accessToken, user } = await registerUser(email, password);
      setAuth(accessToken, user);
      router.push(`/${locale}/dashboard`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      aria-busy={loading}
      aria-describedby={error ? errorId : undefined}
      className="mt-8 space-y-4"
    >
      <AuthError id={errorId} message={error} />
      <AuthField
        label={labels.email}
        type="email"
        required
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        autoComplete="email"
      />
      <AuthField
        label={labels.password}
        type="password"
        required
        minLength={8}
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        autoComplete="new-password"
      />
      <button
        type="submit"
        disabled={loading}
        className="w-full rounded-xl bg-ink py-2.5 text-sm font-semibold text-canvas hover:bg-ink-muted disabled:opacity-60"
      >
        {loading ? "…" : labels.submit}
      </button>
    </form>
  );
}
