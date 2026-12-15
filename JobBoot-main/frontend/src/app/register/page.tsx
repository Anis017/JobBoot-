"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";
import { useLang } from "@/lib/i18n";

export default function RegisterPage() {
  const { lang, t } = useLang();
  const router = useRouter();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await apiFetch("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName,
          email,
          password,
          preferred_lang: lang,
        }),
      });
      router.push("/dashboard");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Registration failed");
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
            {t("registerTitle")}
          </h1>
          {error && (
            <div className="mt-4 rounded-xl bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}
          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label htmlFor="register-fullname" className="block text-xs font-medium text-[#6e6e73]">{t("fullName")}</label>
              <input
                id="register-fullname"
                type="text"
                autoComplete="name"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-[#d2d2d7] bg-white px-3.5 py-2.5 text-sm text-[#1d1d1f] transition-colors focus:border-[#0071e3] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="register-email" className="block text-xs font-medium text-[#6e6e73]">{t("email")}</label>
              <input
                id="register-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-[#d2d2d7] bg-white px-3.5 py-2.5 text-sm text-[#1d1d1f] transition-colors focus:border-[#0071e3] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="register-password" className="block text-xs font-medium text-[#6e6e73]">{t("password")}</label>
              <input
                id="register-password"
                type="password"
                autoComplete="new-password"
                required
                minLength={10}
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
              {loading ? "..." : t("submitRegister")}
            </button>
          </form>
          <p className="mt-6 text-center text-sm text-[#6e6e73]">
            <Link href="/login" className="font-medium text-[#0071e3] hover:underline">
              {t("navLogin")}
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
