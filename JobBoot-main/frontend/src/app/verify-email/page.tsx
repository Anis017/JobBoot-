"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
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
    <div className="mx-auto mt-16 max-w-md px-4">
      <div className="rounded-3xl border border-black/[0.06] bg-white p-8 text-center shadow-sm sm:p-10">
        {state === "pending" && (
          <p className="text-sm text-[#6e6e73]">
            {lang === "fr" ? "Vérification de votre email…" : "Verifying your email…"}
          </p>
        )}
        {state === "done" && (
          <>
            <h1 className="text-2xl font-semibold tracking-[-0.02em] text-[#1d1d1f]">
              {lang === "fr" ? "Email confirmé !" : "Email verified!"}
            </h1>
            <p className="mt-3 text-sm text-[#6e6e73]">
              {lang === "fr"
                ? "Votre adresse est confirmée. Vous pouvez accéder au tableau de bord."
                : "Your address is confirmed. You can now open your dashboard."}
            </p>
            <button
              type="button"
              onClick={() => router.push("/dashboard")}
              className="mt-6 w-full rounded-full bg-[#0071e3] py-2.5 text-sm font-medium text-white hover:bg-[#0077ed]"
            >
              {lang === "fr" ? "Aller au tableau de bord" : "Go to dashboard"}
            </button>
          </>
        )}
        {state === "error" && (
          <>
            <h1 className="text-2xl font-semibold tracking-[-0.02em] text-[#1d1d1f]">
              {lang === "fr" ? "Lien invalide ou expiré" : "Invalid or expired link"}
            </h1>
            <p className="mt-3 text-sm text-[#6e6e73]">
              {lang === "fr"
                ? "Ce lien de vérification a expiré (24 h) ou a déjà été utilisé. Connectez-vous puis renvoyez un lien depuis le tableau de bord."
                : "This verification link has expired (24h) or was already used. Sign in and resend a link from the dashboard."}
            </p>
            <Link
              href="/login"
              className="mt-6 inline-block w-full rounded-full bg-[#0071e3] py-2.5 text-sm font-medium text-white hover:bg-[#0077ed]"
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
    <div className="min-h-screen bg-[#f5f5f7]">
      <Navbar />
      <Suspense fallback={<div className="p-12 text-center text-sm text-[#6e6e73]">…</div>}>
        <VerifyEmailInner />
      </Suspense>
    </div>
  );
}
