"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { Crown, Globe, LogOut } from "lucide-react";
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
    <header className="sticky top-0 z-30 border-b border-black/[0.08] bg-white/80 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-8">
          <Link href="/" className="flex items-center gap-2 text-[#1d1d1f]">
            <span className="flex h-6 w-6 items-center justify-center rounded-md bg-[#1d1d1f] text-[11px] font-semibold tracking-tight text-white">
              JB
            </span>
            <span className="text-[15px] font-semibold tracking-[-0.02em]">JobBoot</span>
          </Link>

          {!user && (
            <nav className="hidden items-center gap-6 text-[13px] font-normal text-[#6e6e73] md:flex">
              <Link href="/#features" className="transition-colors hover:text-[#1d1d1f]">
                {t("navFeatures")}
              </Link>
              <Link href="/#match-check" className="transition-colors hover:text-[#1d1d1f]">
                {t("navMatchCheck")}
              </Link>
              <Link href="/#pricing" className="transition-colors hover:text-[#1d1d1f]">
                {t("navPricing")}
              </Link>
            </nav>
          )}
        </div>

        <div className="flex items-center gap-1.5 sm:gap-2.5">
          <button
            type="button"
            onClick={() => setLang(lang === "fr" ? "en" : "fr")}
            className="inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-1 text-[12px] font-medium text-[#6e6e73] transition-colors hover:bg-[#f5f5f7] hover:text-[#1d1d1f] sm:px-2.5"
            title="Switch FR / EN"
          >
            <Globe className="h-3.5 w-3.5" />
            {lang.toUpperCase()}
          </button>

          {user ? (
            <>
              <span
                className={`hidden items-center gap-1 rounded-full px-3 py-1 text-[12px] font-medium sm:inline-flex ${
                  user.is_owner
                    ? "bg-[#1d1d1f] text-white"
                    : "bg-[#f5f5f7] text-[#1d1d1f]"
                }`}
              >
                {user.is_owner && <Crown className="h-3 w-3" />}
                {user.is_owner ? t("ownerBadge") : user.plan.toUpperCase()}
              </span>
              <Link
                href="/dashboard"
                className="rounded-full bg-[#1d1d1f] px-4 py-1.5 text-[13px] font-medium text-white transition-colors hover:bg-black"
              >
                {t("navDashboard")}
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center justify-center rounded-full p-1.5 text-[#6e6e73] transition-colors hover:bg-[#f5f5f7] hover:text-[#1d1d1f]"
                title={t("navLogout")}
              >
                <LogOut className="h-4 w-4" />
              </button>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className="whitespace-nowrap rounded-full px-2.5 py-1.5 text-[12px] font-normal text-[#1d1d1f] transition-colors hover:bg-[#f5f5f7] sm:px-3.5 sm:text-[13px]"
              >
                {t("navLogin")}
              </Link>
              <Link
                href="/register"
                className="whitespace-nowrap rounded-full bg-[#0071e3] px-3 py-1.5 text-[12px] font-medium text-white transition-colors hover:bg-[#0077ed] sm:px-4 sm:text-[13px]"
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
