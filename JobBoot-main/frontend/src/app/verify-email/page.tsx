"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";
import { useLang } from "@/lib/i18n";

type VerifyState = "pending" | "done" | "error";

function VerifyEmailInner() {
  const { lang } = useLang();
  const router = useRouter();
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [state, setState] = useState<VerifyState>("pending");
  const ranRef = useRef(false);

  useEffect(() => {
    if (ranRef.current) return;
    ranRef.current = true;
    if (!token) {
      setState("error");
      return;
    }
    apiFetch("/api/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token }),
    })
      .then(() => setState("done"))
      .catch(() => setState("error"));
  }, [token]);

  return (
    <div className="relative mx-auto mt-12 max-w-md px-4 pb-16 sm:mt-16">
      <div className="animate-fade-up rounded-3xl border border-black/[0.07] bg-white/95 p-8 text-center shadow-card backdrop-blur sm:p-10">
        {state === "pending" && (
          <div className="flex flex-col items-center gap-3 py-4">
            <Loader2 className="h-7 w-7 animate-spin text-[#0071e3]" />
            <p className="text-sm font-medium text-[#6e6e73]">
              {lang === "fr" ? "Vérification de votre email…" : "Verifying your email…"}
            </p>
          </div>
        )}
        {state === "done" && (
          <>
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <h1 className="mt-5 text-2xl font-bold tracking-[-0.03em] text-[#1d1d1f]">
              {lang === "fr" ? "Email confirmé !" : "Email verified!"}
            </h1>
            <p className="mt-3 text-[14px] leading-relaxed text-[#6e6e73]">
              {lang === "fr"
                ? "Votre adresse est confirmée. Vous pouvez accéder au tableau de bord."
                : "Your address is confirmed. You can now open your dashboard."}
            </p>
            <button
              type="button"
              onClick={() => router.push("/dashboard")}
              className="mt-6 w-full rounded-full bg-[#0071e3] py-3 text-sm font-semibold text-white shadow-glow transition-all hover:bg-[#0077ed]"
            >
              {lang === "fr" ? "Aller au tableau de bord" : "Go to dashboard"}
            </button>
          </>
        )}
        {state === "error" && (
          <>
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-50 text-amber-600">
              <AlertTriangle className="h-6 w-6" />
            </div>
            <h1 className="mt-5 text-2xl font-bold tracking-[-0.03em] text-[#1d1d1f]">
              {lang === "fr" ? "Lien invalide ou expiré" : "Invalid or expired link"}
            </h1>
            <p className="mt-3 text-[14px] leading-relaxed text-[#6e6e73]">
              {lang === "fr"
                ? "Ce lien de vérification a expiré (24 h) ou a déjà été utilisé. Connectez-vous puis renvoyez un lien depuis le tableau de bord."
                : "This verification link has expired (24h) or was already used. Sign in and resend a link from the dashboard."}
            </p>
            <Link
              href="/login"
              className="mt-6 inline-block w-full rounded-full bg-[#0071e3] py-3 text-sm font-semibold text-white shadow-glow transition-all hover:bg-[#0077ed]"
            >
              {lang === "fr" ? "Se connecter" : "Sign in"}
            </Link>
          </>
        )}
      </div>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <div className="relative min-h-screen overflow-hidden bg-[#f5f5f7]">
      <div className="bg-hero-glow pointer-events-none absolute inset-0" />
      <Navbar />
      <Suspense fallback={<div className="p-12 text-center text-sm text-[#6e6e73]">…</div>}>
        <VerifyEmailInner />
      </Suspense>
    </div>
  );
}
