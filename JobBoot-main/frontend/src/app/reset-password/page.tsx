"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function ResetPasswordPage() {
  const { lang } = useLang();
  const router = useRouter();
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setToken(params.get("token") || "");
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (password !== confirm) {
      setError(lang === "fr" ? "Les mots de passe ne correspondent pas." : "Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      await apiFetch("/api/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token, new_password: password }),
      });
      router.push("/login");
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
            {lang === "fr" ? "Nouveau mot de passe" : "New password"}
          </h1>
          {error && (
            <div className="mt-4 rounded-xl bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}
          {!token ? (
            <p className="mt-6 text-sm text-slate-600">
              {lang === "fr"
                ? "Lien de réinitialisation invalide ou expiré. Redemandez-en un depuis la page de connexion."
                : "Invalid or expired reset link. Request a new one from the login page."}
            </p>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <div>
                <label className="block text-xs font-medium text-[#6e6e73]">
                  {lang === "fr" ? "Nouveau mot de passe" : "New password"}
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-[#d2d2d7] bg-white px-3.5 py-2.5 text-sm text-[#1d1d1f] transition-colors focus:border-[#0071e3] focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[#6e6e73]">
                  {lang === "fr" ? "Confirmer" : "Confirm"}
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-[#d2d2d7] bg-white px-3.5 py-2.5 text-sm text-[#1d1d1f] transition-colors focus:border-[#0071e3] focus:outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="w-full rounded-full bg-[#0071e3] py-2.5 text-sm font-medium text-white transition-colors hover:bg-[#0077ed] disabled:opacity-60"
              >
                {loading ? "..." : lang === "fr" ? "Réinitialiser" : "Reset password"}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
