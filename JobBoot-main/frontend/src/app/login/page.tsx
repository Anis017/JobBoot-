"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import type { LoginResponse } from "@/lib/types";

export default function LoginPage() {
  const { lang, t } = useLang();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [mfaToken, setMfaToken] = useState("");
  const [mfaCode, setMfaCode] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await apiFetch<LoginResponse>("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      if (res.mfa_required && res.mfa_token) {
        setMfaToken(res.mfa_token);
        return;
      }
      router.push("/dashboard");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  };

  const handleMfaSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await apiFetch<LoginResponse>("/api/auth/mfa/verify", {
        method: "POST",
        body: JSON.stringify({ mfa_token: mfaToken, code: mfaCode }),
      });
      router.push("/dashboard");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Verification failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#f5f5f7]">
      <Navbar />
      <div className="mx-auto mt-16 max-w-md px-4">
        <div className="rounded-3xl border border-black/[0.06] bg-white p-8 shadow-sm sm:p-10">
          <h1 className="text-2xl font-semibold tracking-[-0.02em] text-[#1d1d1f]">
            {t("loginTitle")}
          </h1>
          {error && (
            <div className="mt-4 rounded-xl bg-red-50 px-3.5 py-2.5 text-sm text-red-700" role="alert">
              {error}
            </div>
          )}
          {mfaToken ? (
            <form onSubmit={handleMfaSubmit} className="mt-6 space-y-4">
              <p className="text-sm text-[#6e6e73]">
                {lang === "fr"
                  ? "Double authentification activée : saisissez le code de votre application (ou un code de secours)."
                  : "Two-factor authentication is on: enter the code from your app (or a backup code)."}
              </p>
              <div>
                <label htmlFor="mfa-code" className="block text-xs font-medium text-[#6e6e73]">
                  {lang === "fr" ? "Code de vérification" : "Verification code"}
                </label>
                <input
                  id="mfa-code"
                  type="text"
                  inputMode="text"
                  autoComplete="one-time-code"
                  required
                  value={mfaCode}
                  onChange={(e) => setMfaCode(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-[#d2d2d7] bg-white px-3.5 py-2.5 text-sm text-[#1d1d1f] transition-colors focus:border-[#0071e3] focus:outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="mt-2 w-full rounded-full bg-[#0071e3] py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#0077ed] disabled:opacity-60"
              >
                {loading ? "..." : lang === "fr" ? "Vérifier" : "Verify"}
              </button>
            </form>
          ) : (
          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label htmlFor="login-email" className="block text-xs font-medium text-[#6e6e73]">{t("email")}</label>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-[#d2d2d7] bg-white px-3.5 py-2.5 text-sm text-[#1d1d1f] transition-colors focus:border-[#0071e3] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="login-password" className="block text-xs font-medium text-[#6e6e73]">{t("password")}</label>
              <input
                id="login-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-[#d2d2d7] bg-white px-3.5 py-2.5 text-sm text-[#1d1d1f] transition-colors focus:border-[#0071e3] focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="mt-2 w-full rounded-full bg-[#0071e3] py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#0077ed] disabled:opacity-60"
            >
              {loading ? "..." : t("submitLogin")}
            </button>
          </form>
          )}
          <p className="mt-6 text-center text-sm text-[#6e6e73]">
            <Link
              href="/forgot-password"
              className="font-medium text-[#0071e3] hover:underline"
            >
              {lang === "fr" ? "Mot de passe oublié ?" : "Forgot password?"}
            </Link>
            {" · "}
            <Link href="/register" className="font-medium text-[#0071e3] hover:underline">
              {t("navRegister")}
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
