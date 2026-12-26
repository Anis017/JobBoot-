"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowUpRight, Crown, Globe, LogOut, Sparkles } from "lucide-react";
import { useLang } from "@/lib/i18n";
import { logout } from "@/lib/api";

interface NavbarProps {
  user?: {
    email: string;
    full_name: string;
    is_owner: boolean;
    plan: string;
  } | null;
}

export function Navbar({ user }: NavbarProps) {
  const { lang, setLang, t } = useLang();
  const router = useRouter();

  const handleLogout = async () => {
    await logout().catch(() => undefined);
    router.push("/");
    router.refresh();
  };

  return (
    <header className="sticky top-0 z-40 border-b border-black/[0.06] bg-white/80 backdrop-blur-xl supports-[backdrop-filter]:bg-white/70">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-8">
          <Link href="/" className="group flex items-center gap-2.5 text-[#1d1d1f]">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-[#1d1d1f] via-[#1e293b] to-[#0071e3] text-[12px] font-bold tracking-tight text-white shadow-sm transition-transform duration-200 group-hover:scale-105">
              <Sparkles className="h-4 w-4" />
            </span>
            <span className="text-[16px] font-bold tracking-[-0.03em]">JobBoot</span>
          </Link>

          {!user && (
            <nav className="hidden items-center gap-1 text-[13px] font-medium text-[#6e6e73] md:flex">
              <Link
                href="/#features"
                className="rounded-full px-3.5 py-1.5 transition-colors hover:bg-black/[0.04] hover:text-[#1d1d1f]"
              >
                {t("navFeatures")}
              </Link>
              <Link
                href="/#match-check"
                className="rounded-full px-3.5 py-1.5 transition-colors hover:bg-black/[0.04] hover:text-[#1d1d1f]"
              >
                {t("navMatchCheck")}
              </Link>
              <Link
                href="/#pricing"
                className="rounded-full px-3.5 py-1.5 transition-colors hover:bg-black/[0.04] hover:text-[#1d1d1f]"
              >
                {t("navPricing")}
              </Link>
            </nav>
          )}
        </div>

        <div className="flex items-center gap-2 sm:gap-3">
          <button
            type="button"
            onClick={() => setLang(lang === "fr" ? "en" : "fr")}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-black/[0.07] bg-white px-2.5 py-1.5 text-[12px] font-semibold text-[#6e6e73] shadow-soft transition-all hover:border-black/[0.15] hover:text-[#1d1d1f]"
            title="Switch FR / EN"
          >
            <Globe className="h-3.5 w-3.5 text-[#0071e3]" />
            {lang.toUpperCase()}
          </button>

          {user ? (
            <>
              <span
                className={`hidden items-center gap-1.5 rounded-full px-3 py-1 text-[12px] font-semibold sm:inline-flex ${
                  user.is_owner
                    ? "bg-gradient-to-r from-[#1d1d1f] to-[#334155] text-white shadow-sm"
                    : "border border-black/[0.08] bg-[#f5f5f7] text-[#1d1d1f]"
                }`}
              >
                {user.is_owner && <Crown className="h-3 w-3 text-amber-400" />}
                {user.is_owner ? t("ownerBadge") : user.plan.toUpperCase()}
              </span>
              <Link
                href="/dashboard"
                className="inline-flex items-center gap-1 rounded-full bg-[#1d1d1f] px-4 py-1.5 text-[13px] font-semibold text-white shadow-sm transition-all hover:bg-black hover:shadow-md"
              >
                {t("navDashboard")}
                <ArrowUpRight className="h-3.5 w-3.5 opacity-75" />
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center justify-center rounded-full border border-black/[0.07] bg-white p-2 text-[#6e6e73] transition-colors hover:bg-[#f5f5f7] hover:text-[#1d1d1f]"
                title={t("navLogout")}
              >
                <LogOut className="h-4 w-4" />
              </button>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className="whitespace-nowrap rounded-full px-3 py-1.5 text-[13px] font-medium text-[#1d1d1f] transition-colors hover:bg-black/[0.04] sm:px-4"
              >
                {t("navLogin")}
              </Link>
              <Link
                href="/register"
                className="whitespace-nowrap rounded-full bg-[#0071e3] px-4 py-2 text-[13px] font-semibold text-white shadow-glow transition-all hover:-translate-y-0.5 hover:bg-[#0077ed]"
              >
                {t("navRegister")}
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
