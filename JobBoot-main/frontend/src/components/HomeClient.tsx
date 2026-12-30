"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Bot,
  Check,
  Chrome,
  Compass,
  FileText,
  Layers,
  Radar,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import { AtsMatchChecker } from "@/components/AtsMatchChecker";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import type { AuthUser } from "@/lib/types";

export function HomeClient() {
  const { lang, t } = useLang();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [selectedSampleIdx, setSelectedSampleIdx] = useState(0);
  const [annualBilling, setAnnualBilling] = useState(false);

  useEffect(() => {
    apiFetch<AuthUser>("/api/auth/me")
      .then(setUser)
      .catch(() => setUser(null));
  }, []);

  const plans = [
    {
      id: "free",
      name: lang === "fr" ? "Gratuit" : "Free",
      monthlyPrice: 0,
      highlight: false,
      desc: lang === "fr" ? "Pour démarrer votre recherche." : "To start your search.",
      features:
        lang === "fr"
          ? [
              "1 veille multi-sources / jour",
              "5 préparations IA / mois",
              "10 pré-remplissages Chrome / mois",
              "Suivi jusqu'à 25 candidatures",
            ]
          : [
              "1 multi-source discovery / day",
              "5 AI preparations / month",
              "10 Chrome autofills / month",
              "Track up to 25 applications",
            ],
    },
    {
      id: "pro",
      name: "Pro",
      monthlyPrice: 19,
      highlight: true,
      desc: lang === "fr" ? "Pour postuler avec précision." : "For focused daily applications.",
      features:
        lang === "fr"
          ? [
              "10 veilles / jour + fiches complètes",
              "100 préparations IA Gemini / mois",
              "300 pré-remplissages Chrome / mois",
              "10 candidatures Email / jour",
            ]
          : [
              "10 discoveries / day + full details",
              "100 Gemini AI preparations / month",
              "300 Chrome autofills / month",
              "10 direct Email applications / day",
            ],
    },
    {
      id: "turbo",
      name: "Turbo",
      monthlyPrice: 39,
      highlight: false,
      desc: lang === "fr" ? "Pour une recherche intensive." : "For high-volume job hunts.",
      features:
        lang === "fr"
          ? [
              "50 veilles / jour",
              "1 000 préparations IA / mois (fair-use)",
              "5 000 pré-remplissages Chrome / mois",
              "30 candidatures Email / jour + 5 000 offres",
            ]
          : [
              "50 discoveries / day",
              "1,000 AI preparations / month (fair use)",
              "5,000 Chrome autofills / month",
              "30 direct Email applies / day + 5,000 jobs",
            ],
    },
  ];

  const sampleJobs = [
    {
      title: "Développeur Full-Stack (Alternance)",
      company: "Alan",
      city: "Paris · Hybride",
      score: 94,
      source: "WTTJ",
      matched: ["Python", "React", "TypeScript", "Docker"],
      missing: ["PostgreSQL", "CI/CD"],
      pitchFr:
        "« Actuellement en Bac+4 informatique avec une pratique concrète de Python, FastAPI et React, je souhaite rejoindre Alan pour contribuer dès le premier mois au développement de vos parcours santé… »",
      pitchEn:
        "“Currently completing my CS degree with hands-on experience in Python, FastAPI, and React, I am excited to join Alan and contribute immediately to your member-facing product…”",
    },
    {
      title: "Backend Python Engineer (Junior)",
      company: "Qonto",
      city: "Paris · Remote OK",
      score: 89,
      source: "Lever",
      matched: ["Python", "FastAPI", "SQL", "Git"],
      missing: ["Kafka", "Kubernetes"],
      pitchFr:
        "« Passionné par les architectures financières fiables, j'ai conçu des API REST performantes en Python/FastAPI et souhaite apporter cette rigueur aux équipes Core Banking de Qonto… »",
      pitchEn:
        "“Passionate about resilient financial backends, I have built high-throughput Python/FastAPI services and want to bring that rigor to Qonto's Core Banking teams…”",
    },
    {
      title: "Software Engineer — Intern / Grad",
      company: "Mistral AI",
      city: "Paris",
      score: 84,
      source: "Ashby",
      matched: ["Python", "TypeScript", "Docker"],
      missing: ["PyTorch", "CUDA"],
      pitchFr:
        "« Habitué à livrer des interfaces React/TypeScript et des backends Python conteneurisés, je suis prêt à accélérer le déploiement de vos outils développeurs chez Mistral AI… »",
      pitchEn:
        "“Experienced in shipping TypeScript interfaces and containerized Python backends, I am ready to help accelerate developer tooling at Mistral AI…”",
    },
  ];

  const activeJob = sampleJobs[selectedSampleIdx] ?? sampleJobs[0];
  const scoreRadius = 20;
  const scoreCircumference = 2 * Math.PI * scoreRadius;
  const scoreOffset = scoreCircumference - (activeJob.score / 100) * scoreCircumference;

  const atsSources = ["Welcome to the Jungle", "Lever", "Greenhouse", "Ashby", "LinkedIn"];

  return (
    <div className="min-h-screen overflow-x-hidden bg-white text-[#1d1d1f] dark:bg-zinc-950 dark:text-zinc-100">
      <Navbar user={user} />

      <main>
        {/* Hero */}
        <section className="relative overflow-hidden pb-16 pt-16 sm:pb-24 sm:pt-24">
          <div className="bg-hero-glow pointer-events-none absolute inset-0" />
          <div className="bg-dot-grid pointer-events-none absolute inset-0 [mask-image:radial-gradient(ellipse_at_center,black_30%,transparent_75%)]" />

          <div className="relative mx-auto max-w-5xl px-4 text-center sm:px-6">
            <div className="animate-fade-up inline-flex items-center gap-2 rounded-full border border-black/[0.08] bg-white/90 px-3.5 py-1.5 text-[12px] font-semibold text-[#1d1d1f] shadow-soft backdrop-blur">
              <span className="h-2 w-2 animate-pulse-soft rounded-full bg-emerald-500" />
              <span>{t("heroBadge")}</span>
            </div>

            <h1 className="animate-fade-up mx-auto mt-6 max-w-4xl text-4xl font-bold tracking-[-0.04em] text-[#1d1d1f] sm:text-6xl sm:leading-[1.06]">
              <span className="text-gradient-brand">{t("heroTitle")}</span>
            </h1>

            <p className="animate-fade-up mx-auto mt-6 max-w-2xl text-lg leading-relaxed text-[#6e6e73] sm:text-[19px]">
              {t("heroSubtitle")}
            </p>

            <div className="animate-fade-up mt-9 flex flex-wrap items-center justify-center gap-3.5">
              <Link
                href={user ? "/dashboard" : "/register"}
                className="inline-flex items-center gap-2 rounded-full bg-[#0071e3] px-7 py-3.5 text-[15px] font-semibold text-white shadow-glow transition-all hover:-translate-y-0.5 hover:bg-[#0077ed]"
              >
                {user ? t("navDashboard") : t("heroCtaPrimary")}
                <ArrowRight className="h-4 w-4" />
              </Link>
              <a
                href="#match-check"
                className="inline-flex items-center gap-2 rounded-full border border-black/[0.1] bg-white px-7 py-3.5 text-[15px] font-semibold text-[#1d1d1f] shadow-soft transition-all hover:-translate-y-0.5 hover:border-black/[0.2] hover:bg-[#f5f5f7]"
              >
                <Zap className="h-4 w-4 text-[#0071e3]" />
                {t("heroCtaSecondaryDemo")}
              </a>
            </div>

            {/* Supported ATS strip */}
            <div className="mt-12 flex flex-wrap items-center justify-center gap-2 text-[12px] text-[#86868b]">
              <span className="mr-1 font-medium">
                {lang === "fr" ? "Compatible avec :" : "Works seamlessly with:"}
              </span>
              {atsSources.map((src) => (
                <span
                  key={src}
                  className="rounded-full border border-black/[0.06] bg-white/80 px-3 py-1 font-medium text-[#6e6e73] shadow-soft"
                >
                  {src}
                </span>
              ))}
            </div>
          </div>
        </section>

        {/* Interactive Product Window Preview */}
        <section className="mx-auto max-w-6xl px-4 pb-24 sm:px-6">
          <div className="rounded-[28px] border border-black/[0.08] bg-gradient-to-b from-[#f5f5f7] to-[#ebebf0] p-2.5 shadow-window dark:border-white/10 dark:from-zinc-900 dark:to-zinc-950 sm:p-4">
            <div className="overflow-hidden rounded-[20px] border border-black/[0.06] bg-white">
              {/* Window chrome */}
              <div className="flex items-center justify-between gap-2 border-b border-black/[0.06] bg-[#fafafa] px-4 py-3">
                <div className="flex shrink-0 items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#ff5f57]" />
                  <span className="h-2.5 w-2.5 rounded-full bg-[#febc2e]" />
                  <span className="h-2.5 w-2.5 rounded-full bg-[#28c840]" />
                </div>
                <div className="flex items-center gap-2 rounded-lg border border-black/[0.05] bg-white px-3 py-1 text-[11px] font-medium text-[#6e6e73] shadow-sm">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                  <span className="truncate">
                    app.jobboot.app — {lang === "fr" ? "Veille & Candidatures" : "Discovery & Tailoring"}
                  </span>
                </div>
                <span className="hidden items-center gap-1 rounded-full bg-[#eef6ff] px-2.5 py-0.5 text-[11px] font-semibold text-[#0071e3] sm:inline-flex">
                  <Chrome className="h-3 w-3" />
                  MV3 Ready
                </span>
              </div>

              <div className="grid divide-y divide-black/[0.06] md:grid-cols-12 md:divide-x md:divide-y-0">
                {/* Left: Clickable Scored Jobs */}
                <div className="p-5 md:col-span-5">
                  <div className="mb-3.5 flex items-center justify-between">
                    <span className="text-[11px] font-bold uppercase tracking-wider text-[#86868b]">
                      {lang === "fr" ? "Offres scorées (cliquez)" : "Scored matches (click)"}
                    </span>
                    <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-[#0071e3]">
                      <span className="h-1.5 w-1.5 rounded-full bg-[#0071e3]" />
                      {lang === "fr" ? "4 sources actives" : "4 active sources"}
                    </span>
                  </div>

                  <div className="space-y-2.5">
                    {sampleJobs.map((job, idx) => {
                      const isActive = idx === selectedSampleIdx;
                      return (
                        <button
                          key={job.title}
                          type="button"
                          onClick={() => setSelectedSampleIdx(idx)}
                          className={`w-full rounded-2xl border p-3.5 text-left transition-all ${
                            isActive
                              ? "border-[#0071e3]/40 bg-[#eef6ff]/65 shadow-sm ring-2 ring-[#0071e3]/10 dark:bg-[#0071e3]/15"
                              : "border-black/[0.06] bg-white hover:border-black/[0.14] hover:bg-[#fbfbfd] dark:border-white/10 dark:bg-zinc-900 dark:hover:bg-zinc-800/80"
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <p className="text-[14px] font-semibold text-[#1d1d1f]">{job.title}</p>
                              <p className="mt-0.5 text-[12px] text-[#6e6e73]">
                                {job.company} · {job.city} · {job.source}
                              </p>
                            </div>
                            <span
                              className={`tabular-nums shrink-0 rounded-full px-2.5 py-0.5 text-[12px] font-bold ${
                                isActive
                                  ? "bg-[#0071e3] text-white"
                                  : "bg-[#f5f5f7] text-[#1d1d1f]"
                              }`}
                            >
                              {job.score}%
                            </span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Right: Live Detail Pane */}
                <div className="bg-[#fbfbfd] p-5 sm:p-6 md:col-span-7">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-black/[0.06] pb-4">
                    <div className="flex items-center gap-3.5">
                      <div className="relative flex h-12 w-12 shrink-0 items-center justify-center">
                        <svg className="h-12 w-12 -rotate-90" viewBox="0 0 48 48">
                          <circle
                            cx="24"
                            cy="24"
                            r={scoreRadius}
                            fill="none"
                            stroke="#e5e7eb"
                            strokeWidth="4"
                          />
                          <circle
                            cx="24"
                            cy="24"
                            r={scoreRadius}
                            fill="none"
                            stroke="#0071e3"
                            strokeWidth="4"
                            strokeLinecap="round"
                            strokeDasharray={scoreCircumference}
                            strokeDashoffset={scoreOffset}
                            className="transition-all duration-500"
                          />
                        </svg>
                        <span className="tabular-nums absolute text-[11px] font-bold text-[#1d1d1f]">
                          {activeJob.score}%
                        </span>
                      </div>
                      <div>
                        <p className="text-[15px] font-bold text-[#1d1d1f]">
                          {activeJob.title} — {activeJob.company}
                        </p>
                        <p className="text-[12px] text-[#6e6e73]">
                          {lang === "fr"
                            ? "Analyse CV + Lettre Gemini + Extension Chrome MV3"
                            : "Resume gap + Gemini Letter + Chrome MV3 Extension"}
                        </p>
                      </div>
                    </div>

                    <Link
                      href={user ? "/dashboard" : "/register"}
                      className="inline-flex items-center gap-1.5 rounded-full bg-[#0071e3] px-3.5 py-1.5 text-[12px] font-semibold text-white shadow-sm transition-colors hover:bg-[#0077ed]"
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      {lang === "fr" ? "Pré-remplir ATS" : "Autofill ATS"}
                    </Link>
                  </div>

                  <div className="mt-4 space-y-4 text-left">
                    <div>
                      <p className="text-[11px] font-bold uppercase tracking-wider text-[#86868b]">
                        {lang === "fr" ? "Mots-clés détectés vs manquants" : "Matched vs missing keywords"}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {activeJob.matched.map((kw) => (
                          <span
                            key={kw}
                            className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[12px] font-medium text-emerald-700"
                          >
                            <Check className="h-3 w-3" />
                            {kw}
                          </span>
                        ))}
                        {activeJob.missing.map((kw) => (
                          <span
                            key={kw}
                            className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[12px] font-medium text-amber-800"
                          >
                            + {kw}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className="rounded-2xl border border-black/[0.06] bg-white p-4 shadow-soft">
                      <div className="flex items-center justify-between">
                        <p className="text-[11px] font-bold uppercase tracking-wider text-[#86868b]">
                          {lang === "fr" ? "Accroche générée à partir de votre CV" : "Tailored pitch from your resume"}
                        </p>
                        <span className="rounded-md bg-[#eef6ff] px-2 py-0.5 text-[10px] font-semibold text-[#0071e3]">
                          Gemini AI
                        </span>
                      </div>
                      <p className="mt-2 text-[13px] leading-relaxed text-[#1d1d1f]">
                        {lang === "fr" ? activeJob.pitchFr : activeJob.pitchEn}
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <AtsMatchChecker />

        {/* Editorial Bento Features */}
        <section id="features" className="mx-auto max-w-6xl px-4 py-24 sm:px-6">
          <div className="max-w-2xl">
            <span className="text-[12px] font-bold uppercase tracking-wider text-[#0071e3]">
              {lang === "fr" ? "Workflow complet" : "End-to-end workflow"}
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-[-0.03em] text-[#1d1d1f] sm:text-4xl">
              {lang === "fr"
                ? "Conçu pour la qualité, pas pour le spam."
                : "Built for precision, not mass-spam."}
            </h2>
            <p className="mt-3 text-[17px] text-[#6e6e73]">
              {lang === "fr"
                ? "Chaque étape de votre recherche réunie dans un outil rapide et lisible."
                : "Every step of your job search in one calm, fast workspace."}
            </p>
          </div>

          <div className="mt-12 grid gap-6 md:grid-cols-3">
            {/* Feature 1 */}
            <div className="group flex flex-col justify-between rounded-3xl border border-black/[0.06] bg-[#f5f5f7] p-8 transition-all hover:-translate-y-1 hover:bg-white hover:shadow-card dark:border-white/10 dark:bg-zinc-900 dark:hover:bg-zinc-800/80">
              <div>
                <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-white text-[#0071e3] shadow-soft">
                  <Radar className="h-5 w-5" />
                </div>
                <span className="mt-5 block text-[11px] font-bold uppercase tracking-wider text-[#86868b]">
                  01 · Discovery
                </span>
                <h3 className="mt-2 text-xl font-bold tracking-[-0.02em] text-[#1d1d1f]">
                  {t("feat1Title")}
                </h3>
                <p className="mt-3 text-[15px] leading-relaxed text-[#6e6e73]">{t("feat1Desc")}</p>
              </div>
              <div className="mt-6 flex flex-wrap gap-1.5 rounded-2xl border border-black/[0.05] bg-white p-3">
                {["WTTJ", "Lever", "Greenhouse", "Ashby"].map((src) => (
                  <span key={src} className="rounded-lg bg-[#f5f5f7] px-2.5 py-1 text-[11px] font-semibold text-[#1d1d1f]">
                    {src}
                  </span>
                ))}
              </div>
            </div>

            {/* Feature 2 */}
            <div className="group flex flex-col justify-between rounded-3xl border border-black/[0.06] bg-[#f5f5f7] p-8 transition-all hover:-translate-y-1 hover:bg-white hover:shadow-card dark:border-white/10 dark:bg-zinc-900 dark:hover:bg-zinc-800/80">
              <div>
                <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-white text-indigo-600 shadow-soft">
                  <Bot className="h-5 w-5" />
                </div>
                <span className="mt-5 block text-[11px] font-bold uppercase tracking-wider text-[#86868b]">
                  02 · Tailoring
                </span>
                <h3 className="mt-2 text-xl font-bold tracking-[-0.02em] text-[#1d1d1f]">
                  {t("feat2Title")}
                </h3>
                <p className="mt-3 text-[15px] leading-relaxed text-[#6e6e73]">{t("feat2Desc")}</p>
              </div>
              <div className="mt-6 space-y-1.5 rounded-2xl border border-black/[0.05] bg-white p-3 text-[11px]">
                <div className="flex items-center justify-between text-[#6e6e73]">
                  <span className="flex items-center gap-1.5 font-medium text-[#1d1d1f]">
                    <FileText className="h-3.5 w-3.5 text-indigo-600" />
                    CV_Tailored.pdf
                  </span>
                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-semibold text-emerald-700">
                    ATS 94%
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#f5f5f7]">
                  <div className="h-full w-[94%] rounded-full bg-gradient-to-r from-[#0071e3] to-indigo-600" />
                </div>
              </div>
            </div>

            {/* Feature 3 */}
            <div className="group flex flex-col justify-between rounded-3xl border border-black/[0.06] bg-[#f5f5f7] p-8 transition-all hover:-translate-y-1 hover:bg-white hover:shadow-card dark:border-white/10 dark:bg-zinc-900 dark:hover:bg-zinc-800/80">
              <div>
                <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-white text-emerald-600 shadow-soft">
                  <Chrome className="h-5 w-5" />
                </div>
                <span className="mt-5 block text-[11px] font-bold uppercase tracking-wider text-[#86868b]">
                  03 · Autofill
                </span>
                <h3 className="mt-2 text-xl font-bold tracking-[-0.02em] text-[#1d1d1f]">
                  {t("feat3Title")}
                </h3>
                <p className="mt-3 text-[15px] leading-relaxed text-[#6e6e73]">{t("feat3Desc")}</p>
              </div>
              <div className="mt-6 flex items-center justify-between rounded-2xl border border-black/[0.05] bg-white p-3 text-[11px]">
                <span className="flex items-center gap-1.5 font-semibold text-[#1d1d1f]">
                  <Layers className="h-3.5 w-3.5 text-emerald-600" />
                  {lang === "fr" ? "Champs détectés" : "Detected fields"}
                </span>
                <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 font-bold text-emerald-700">
                  12 / 12 ✓
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* Pricing */}
        <section id="pricing" className="border-t border-black/[0.06] bg-[#f5f5f7] py-24">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="mx-auto max-w-xl text-center">
              <h2 className="text-3xl font-bold tracking-[-0.03em] text-[#1d1d1f] sm:text-4xl">
                {t("pricingTitle")}
              </h2>
              <p className="mt-3 text-[16px] text-[#6e6e73]">{t("pricingSubtitle")}</p>

              {/* Billing Cycle Toggle */}
              <div className="mt-7 inline-flex items-center gap-1 rounded-full border border-black/[0.08] bg-white p-1 shadow-soft">
                <button
                  type="button"
                  onClick={() => setAnnualBilling(false)}
                  className={`rounded-full px-4 py-1.5 text-[13px] font-semibold transition-all ${
                    !annualBilling ? "bg-[#1d1d1f] text-white shadow-sm" : "text-[#6e6e73] hover:text-[#1d1d1f]"
                  }`}
                >
                  {lang === "fr" ? "Mensuel" : "Monthly"}
                </button>
                <button
                  type="button"
                  onClick={() => setAnnualBilling(true)}
                  className={`inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-[13px] font-semibold transition-all ${
                    annualBilling ? "bg-[#1d1d1f] text-white shadow-sm" : "text-[#6e6e73] hover:text-[#1d1d1f]"
                  }`}
                >
                  {lang === "fr" ? "Annuel" : "Annual"}
                  <span className="rounded-full bg-emerald-500/20 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                    -20%
                  </span>
                </button>
              </div>
            </div>

            <div className="mt-12 grid gap-6 lg:grid-cols-3">
              {plans.map((p) => {
                const displayPrice =
                  p.monthlyPrice === 0
                    ? "0€"
                    : annualBilling
                    ? `${Math.round(p.monthlyPrice * 0.8)}€`
                    : `${p.monthlyPrice}€`;
                return (
                  <div
                    key={p.id}
                    className={`relative flex flex-col justify-between rounded-3xl p-8 transition-all ${
                      p.highlight
                        ? "border-2 border-[#0071e3] bg-white shadow-card"
                        : "border border-black/[0.07] bg-white shadow-soft hover:shadow-card"
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between">
                        <h3 className="text-xl font-bold text-[#1d1d1f]">{p.name}</h3>
                        {p.highlight && (
                          <span className="rounded-full bg-[#eef6ff] px-3 py-1 text-[11px] font-bold text-[#0071e3]">
                            {lang === "fr" ? "Populaire" : "Popular"}
                          </span>
                        )}
                      </div>
                      <p className="mt-1.5 text-[13px] text-[#6e6e73]">{p.desc}</p>
                      <div className="mt-6">
                        <div className="flex items-baseline gap-1.5">
                          <span className="tabular-nums text-4xl font-bold tracking-[-0.03em] text-[#1d1d1f]">
                            {displayPrice}
                          </span>
                          <span className="text-[13px] text-[#6e6e73]">{t("perMonth")}</span>
                        </div>
                        {annualBilling && p.monthlyPrice > 0 && (
                          <p className="mt-1 text-[12px] text-[#6e6e73]">
                            {lang === "fr"
                              ? `Facturé ${Math.round(p.monthlyPrice * 0.8) * 12}€ / an (-20%)`
                              : `Billed ${Math.round(p.monthlyPrice * 0.8) * 12}€ / year (-20%)`}
                          </p>
                        )}
                      </div>
                      <ul className="mt-7 space-y-3.5">
                        {p.features.map((f) => (
                          <li key={f} className="flex items-start gap-2.5 text-[14px] text-[#1d1d1f]">
                            <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#eef6ff] text-[#0071e3]">
                              <Check className="h-3.5 w-3.5" />
                            </span>
                            <span>{f}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <Link
                      href={
                        user
                          ? `/dashboard?tab=billing&cycle=${annualBilling ? "annual" : "monthly"}&plan=${p.id}`
                          : `/register?plan=${p.id}&cycle=${annualBilling ? "annual" : "monthly"}`
                      }
                      className={`mt-8 block rounded-full py-3 text-center text-[14px] font-semibold transition-all ${
                        p.highlight
                          ? "bg-[#0071e3] text-white shadow-glow hover:-translate-y-0.5 hover:bg-[#0077ed]"
                          : "bg-[#f5f5f7] text-[#1d1d1f] hover:bg-[#e8e8ed]"
                      }`}
                    >
                      {user?.plan === p.id ? t("currentPlan") : t("choosePlan")}
                    </Link>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-black/[0.06] bg-white py-10">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 text-[13px] text-[#6e6e73] sm:px-6">
          <div className="flex items-center gap-2.5">
            <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-[#1d1d1f] text-white">
              <Compass className="h-3.5 w-3.5" />
            </span>
            <span className="font-semibold text-[#1d1d1f]">JobBoot</span>
            <span className="text-[#86868b]">· {t("brandTag")}</span>
          </div>
          <span className="text-[12px] text-[#86868b]">
            FR / EN · Chrome MV3 · Lever · Greenhouse · Ashby · WTTJ · LinkedIn
          </span>
        </div>
      </footer>
    </div>
  );
}
