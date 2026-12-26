"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, Lock } from "lucide-react";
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
    <div className="relative min-h-screen overflow-hidden bg-[#f5f5f7]">
      <div className="bg-hero-glow pointer-events-none absolute inset-0" />
      <div className="bg-dot-grid pointer-events-none absolute inset-0 opacity-60 [mask-image:radial-gradient(ellipse_at_center,black_20%,transparent_75%)]" />
      <Navbar />

      <div className="relative mx-auto mt-12 max-w-md px-4 pb-16 sm:mt-16">
        <div className="animate-fade-up rounded-3xl border border-black/[0.07] bg-white/95 p-8 shadow-card backdrop-blur sm:p-10">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#eef6ff] text-[#0071e3]">
            <Lock className="h-5 w-5" />
          </div>
          <h1 className="mt-5 text-2xl font-bold tracking-[-0.03em] text-[#1d1d1f]">
            {lang === "fr" ? "Nouveau mot de passe" : "New password"}
          </h1>

          {error && (
            <div className="mt-5 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-[13px] font-medium text-red-700">
              {error}
            </div>
          )}

          {!token ? (
            <p className="mt-5 text-[14px] leading-relaxed text-[#6e6e73]">
              {lang === "fr"
                ? "Lien de réinitialisation invalide ou expiré. Redemandez-en un depuis la page de connexion."
                : "Invalid or expired reset link. Request a new one from the login page."}
            </p>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <div>
                <label className="block text-[12px] font-semibold text-[#1d1d1f]">
                  {lang === "fr" ? "Nouveau mot de passe" : "New password"}
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-[#d2d2d7] bg-[#fbfbfd] px-3.5 py-2.5 text-sm text-[#1d1d1f] transition-all focus:border-[#0071e3] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#0071e3]/10"
                />
              </div>
              <div>
                <label className="block text-[12px] font-semibold text-[#1d1d1f]">
                  {lang === "fr" ? "Confirmer" : "Confirm"}
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={confirm}
                  onChange={(e) => setConfirm(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-[#d2d2d7] bg-[#fbfbfd] px-3.5 py-2.5 text-sm text-[#1d1d1f] transition-all focus:border-[#0071e3] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#0071e3]/10"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="flex w-full items-center justify-center gap-2 rounded-full bg-[#0071e3] py-3 text-sm font-semibold text-white shadow-glow transition-all hover:bg-[#0077ed] disabled:opacity-60"
              >
                {loading ? "..." : lang === "fr" ? "Réinitialiser" : "Reset password"}
                {!loading && <ArrowRight className="h-4 w-4" />}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
