"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function ForgotPasswordPage() {
  const { lang } = useLang();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await apiFetch("/api/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email }),
      });
      setSent(true);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Request failed");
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
            {lang === "fr" ? "Mot de passe oublié" : "Forgot password"}
          </h1>
          {error && (
            <div className="mt-4 rounded-xl bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}
          {sent ? (
            <div className="mt-6 space-y-4">
              <p className="text-sm text-slate-600">
                {lang === "fr"
                  ? "Si cet email correspond à un compte, un lien de réinitialisation vient d'être envoyé (valide 1 heure)."
                  : "If this email matches an account, a reset link was just sent (valid 1 hour)."}
              </p>
              <button
                type="button"
                onClick={() => router.push("/login")}
                className="w-full rounded-full bg-[#0071e3] py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#0077ed]"
              >
                {lang === "fr" ? "Retour à la connexion" : "Back to login"}
              </button>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <div>
                <label className="block text-xs font-medium text-[#6e6e73]">
                  {lang === "fr" ? "Email" : "Email"}
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-[#d2d2d7] bg-white px-3.5 py-2.5 text-sm text-[#1d1d1f] transition-colors focus:border-[#0071e3] focus:outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-full bg-[#0071e3] py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#0077ed] disabled:opacity-60"
              >
                {loading ? "..." : lang === "fr" ? "Envoyer le lien" : "Send reset link"}
              </button>
            </form>
          )}
          <p className="mt-6 text-center text-sm text-[#6e6e73]">
            <Link href="/login" className="font-medium text-[#0071e3] hover:underline">
              {lang === "fr" ? "Retour à la connexion" : "Back to login"}
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
