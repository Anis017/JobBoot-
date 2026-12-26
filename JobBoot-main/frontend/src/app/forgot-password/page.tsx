"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, CheckCircle2, Mail } from "lucide-react";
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
    <div className="relative min-h-screen overflow-hidden bg-[#f5f5f7]">
      <div className="bg-hero-glow pointer-events-none absolute inset-0" />
      <div className="bg-dot-grid pointer-events-none absolute inset-0 opacity-60 [mask-image:radial-gradient(ellipse_at_center,black_20%,transparent_75%)]" />
      <Navbar />

      <div className="relative mx-auto mt-12 max-w-md px-4 pb-16 sm:mt-16">
        <div className="animate-fade-up rounded-3xl border border-black/[0.07] bg-white/95 p-8 shadow-card backdrop-blur sm:p-10">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#eef6ff] text-[#0071e3]">
            {sent ? <CheckCircle2 className="h-5 w-5 text-emerald-600" /> : <Mail className="h-5 w-5" />}
          </div>
          <h1 className="mt-5 text-2xl font-bold tracking-[-0.03em] text-[#1d1d1f]">
            {lang === "fr" ? "Mot de passe oublié" : "Forgot password"}
          </h1>

          {error && (
            <div className="mt-5 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-[13px] font-medium text-red-700">
              {error}
            </div>
          )}

          {sent ? (
            <div className="mt-5 space-y-5">
              <p className="text-[14px] leading-relaxed text-[#6e6e73]">
                {lang === "fr"
                  ? "Si cet email correspond à un compte, un lien de réinitialisation vient d'être envoyé (valide 1 heure)."
                  : "If this email matches an account, a reset link was just sent (valid 1 hour)."}
              </p>
              <button
                type="button"
                onClick={() => router.push("/login")}
                className="flex w-full items-center justify-center gap-2 rounded-full bg-[#0071e3] py-3 text-sm font-semibold text-white shadow-glow transition-all hover:bg-[#0077ed]"
              >
                {lang === "fr" ? "Retour à la connexion" : "Back to login"}
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <div>
                <label className="block text-[12px] font-semibold text-[#1d1d1f]">
                  Email
                </label>
                <div className="relative mt-1.5">
                  <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#86868b]" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="vous@exemple.fr"
                    className="w-full rounded-xl border border-[#d2d2d7] bg-[#fbfbfd] py-2.5 pl-10 pr-3.5 text-sm text-[#1d1d1f] transition-all focus:border-[#0071e3] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#0071e3]/10"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={loading}
                className="flex w-full items-center justify-center gap-2 rounded-full bg-[#0071e3] py-3 text-sm font-semibold text-white shadow-glow transition-all hover:-translate-y-0.5 hover:bg-[#0077ed] disabled:opacity-60"
              >
                {loading ? "..." : lang === "fr" ? "Envoyer le lien" : "Send reset link"}
                {!loading && <ArrowRight className="h-4 w-4" />}
              </button>
            </form>
          )}

          <p className="mt-7 border-t border-black/[0.06] pt-5 text-center text-[13px] text-[#6e6e73]">
            <Link href="/login" className="font-semibold text-[#0071e3] hover:underline">
              {lang === "fr" ? "Retour à la connexion" : "Back to login"}
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
