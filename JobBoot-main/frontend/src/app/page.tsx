"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, Check } from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { apiFetch } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import type { AuthUser } from "@/lib/types";

interface MatchResult {
  score: number;
  summary: string;
  matched_keywords: string[];
  missing_keywords: string[];
  tips: string[];
}

export default function HomePage() {
  const { lang, t } = useLang();
  const [user, setUser] = useState<AuthUser | null>(null);

  // Interactive ATS Match Check state
  const [cvSample, setCvSample] = useState(
    lang === "fr"
      ? "Étudiant Bac+4 en informatique. Compétences : Python, FastAPI, React, TypeScript, SQL, Docker, Git."
      : "CS student. Skills: Python, FastAPI, React, TypeScript, SQL, Docker, Git."
  );
  const [jobSample, setJobSample] = useState(
    lang === "fr"
      ? "Alternance Développeur Full-Stack Python / React. Stack : Python, FastAPI, React, TypeScript, PostgreSQL, Docker, Kubernetes, CI/CD."
      : "Full-Stack Developer Python / React. Stack: Python, FastAPI, React, TypeScript, PostgreSQL, Docker, Kubernetes, CI/CD."
  );
  const [matchResult, setMatchResult] = useState<MatchResult | null>(null);
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    // Sonde de session (cookie httpOnly) : 401 anonyme -> user null
    apiFetch<AuthUser>("/api/auth/me")
      .then(setUser)
      .catch(() => setUser(null));
  }, []);

  const runMatchCheck = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (cvSample.trim().length < 10 || jobSample.trim().length < 10) return;
    setChecking(true);
    try {
      const res = await apiFetch<MatchResult>("/api/public/match-check", {
        method: "POST",
        body: JSON.stringify({
          cv_text: cvSample,
          job_description: jobSample,
          lang,
        }),
      });
      setMatchResult(res);
    } catch {
      // Clean offline fallback if backend is not reachable in static preview
      const cvLow = cvSample.toLowerCase();
      const tokens = ["python", "fastapi", "react", "typescript", "sql", "postgresql", "docker", "kubernetes", "ci/cd", "git"];
      const jobTokens = tokens.filter((tk) => jobSample.toLowerCase().includes(tk));
      const matched = jobTokens.filter((tk) => cvLow.includes(tk));
      const missing = jobTokens.filter((tk) => !cvLow.includes(tk));
      const score = jobTokens.length ? Math.round(30 + (matched.length / jobTokens.length) * 68) : 72;
      setMatchResult({
        score,
        summary:
          lang === "fr"
            ? `Adéquation calculée : ${score}% (${matched.length} compétences alignées).`
            : `Calculated match: ${score}% (${matched.length} aligned skills).`,
        matched_keywords: matched,
        missing_keywords: missing,
        tips:
          lang === "fr"
            ? [
                missing.length
                  ? `Ajoutez si vous les maîtrisez : ${missing.join(", ")}.`
                  : "Votre stack couvre les attentes principales.",
                "Chiffrez 2 réalisations concrètes en haut de votre CV.",
                "Adaptez l'intitulé de votre profil à l'offre visée.",
              ]
            : [
                missing.length
                  ? `Add if applicable: ${missing.join(", ")}.`
                  : "Your core stack matches the main requirements.",
                "Quantify 2 concrete achievements at the top of your resume.",
                "Mirror the exact target role title in your headline.",
              ],
      });
    } finally {
      setChecking(false);
    }
  };

  const plans = [
    {
      id: "free",
      name: lang === "fr" ? "Gratuit" : "Free",
      price: "0€",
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
      price: "19€",
      highlight: true,
      desc: lang === "fr" ? "Pour postuler avec précision." : "For focused daily applications.",
      features:
        lang === "fr"
          ? [
              "10 veilles / jour + fiches complètes",
              "100 préparations IA Gemini 4 / mois",
              "300 pré-remplissages Chrome / mois",
              "10 candidatures Email / jour",
            ]
          : [
              "10 discoveries / day + full details",
              "100 Gemini 4 preparations / month",
              "300 Chrome autofills / month",
              "10 direct Email applications / day",
            ],
    },
    {
      id: "turbo",
      name: "Turbo",
      price: "39€",
      highlight: false,
      desc: lang === "fr" ? "Pour une recherche intensive." : "For high-volume job hunts.",
      features:
        lang === "fr"
          ? [
              "50 veilles / jour",
              "IA & Extension Chrome illimitées",
              "30 candidatures Email / jour",
              "Suivi illimité + support prioritaire",
            ]
          : [
              "50 discoveries / day",
              "Unlimited AI & Chrome Extension",
              "30 direct Email applications / day",
              "Unlimited tracker + priority support",
            ],
    },
  ];

  const sampleJobs = [
    { title: "Développeur Full-Stack (Alternance)", company: "Alan", city: "Paris · Hybride", score: 94, source: "WTTJ" },
    { title: "Backend Python Engineer (Junior)", company: "Qonto", city: "Paris", score: 89, source: "Lever" },
    { title: "Software Engineer — Intern / Grad", company: "Mistral AI", city: "Paris", score: 84, source: "Ashby" },
  ];

  return (
    <div className="min-h-screen bg-white text-[#1d1d1f]">
      <Navbar user={user} />

      <main>
        {/* Hero */}
        <section className="mx-auto max-w-5xl px-4 pb-16 pt-20 text-center sm:px-6 sm:pt-28">
          <p className="text-[13px] font-medium tracking-wide text-[#6e6e73]">
            {t("heroBadge")}
          </p>
          <h1 className="mx-auto mt-4 max-w-3xl text-4xl font-semibold tracking-[-0.035em] text-[#1d1d1f] sm:text-6xl sm:leading-[1.06]">
            {t("heroTitle")}
          </h1>
          <p className="mx-auto mt-6 max-w-2xl text-lg leading-relaxed text-[#6e6e73] sm:text-[19px]">
            {t("heroSubtitle")}
          </p>

          <div className="mt-9 flex flex-wrap items-center justify-center gap-3.5">
            <Link
              href={user ? "/dashboard" : "/register"}
              className="inline-flex items-center gap-2 rounded-full bg-[#0071e3] px-6 py-3 text-[15px] font-medium text-white transition-colors hover:bg-[#0077ed]"
            >
              {user ? t("navDashboard") : t("heroCtaPrimary")}
            </Link>
            <a
              href="#match-check"
              className="inline-flex items-center gap-1.5 rounded-full border border-[#0071e3] px-6 py-3 text-[15px] font-medium text-[#0071e3] transition-colors hover:bg-[#0071e3]/5"
            >
              {t("heroCtaSecondaryDemo")}
              <ArrowRight className="h-4 w-4" />
            </a>
          </div>
        </section>

        {/* Product Window Preview */}
        <section className="mx-auto max-w-6xl px-4 pb-24 sm:px-6">
          <div className="overflow-hidden rounded-3xl border border-black/[0.08] bg-[#f5f5f7] p-3 sm:p-5">
            <div className="overflow-hidden rounded-2xl border border-black/[0.06] bg-white">
              {/* macOS Window Chrome */}
              <div className="flex items-center justify-between border-b border-black/[0.06] bg-[#fafafa] px-4 py-3">
                <div className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-[#ff5f57]" />
                  <span className="h-2.5 w-2.5 rounded-full bg-[#febc2e]" />
                  <span className="h-2.5 w-2.5 rounded-full bg-[#28c840]" />
                </div>
                <span className="text-[12px] font-medium text-[#6e6e73]">
                  app.jobboot.app — {lang === "fr" ? "Veille & Candidatures" : "Discovery & Tailoring"}
                </span>
                <span className="w-10" />
              </div>

              {/* Split Workspace Preview */}
              <div className="grid divide-y divide-black/[0.06] md:grid-cols-12 md:divide-x md:divide-y-0">
                <div className="p-5 md:col-span-5">
                  <div className="mb-3 flex items-center justify-between">
                    <span className="text-[12px] font-semibold uppercase tracking-wider text-[#86868b]">
                      {lang === "fr" ? "Offres scorées" : "Scored matches"}
                    </span>
                    <span className="text-[12px] text-[#0071e3]">
                      {lang === "fr" ? "4 sources actives" : "4 active sources"}
                    </span>
                  </div>
                  <div className="space-y-2.5">
                    {sampleJobs.map((job, idx) => (
                      <div
                        key={job.title}
                        className={`rounded-xl border p-3.5 transition-colors ${
                          idx === 0
                            ? "border-[#0071e3]/30 bg-[#eef6ff]/50"
                            : "border-black/[0.06] bg-white"
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <p className="text-[14px] font-semibold text-[#1d1d1f]">{job.title}</p>
                            <p className="mt-0.5 text-[12px] text-[#6e6e73]">
                              {job.company} · {job.city} · {job.source}
                            </p>
                          </div>
                          <span className="shrink-0 rounded-full bg-[#1d1d1f] px-2.5 py-0.5 text-[12px] font-semibold text-white">
                            {job.score}%
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="bg-[#fbfbfd] p-5 md:col-span-7">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-black/[0.06] pb-3.5">
                    <div>
                      <p className="text-[14px] font-semibold text-[#1d1d1f]">
                        Développeur Full-Stack (Alternance) — Alan
                      </p>
                      <p className="text-[12px] text-[#6e6e73]">
                        {lang === "fr"
                          ? "Analyse CV + Lettre + Extension Chrome MV3"
                          : "Resume gap + Cover letter + Chrome MV3 Extension"}
                      </p>
                    </div>
                    <span className="rounded-full bg-[#0071e3] px-3 py-1 text-[12px] font-medium text-white">
                      {lang === "fr" ? "Pré-remplir ATS" : "Autofill ATS"}
                    </span>
                  </div>

                  <div className="mt-4 space-y-4 text-left">
                    <div>
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-[#86868b]">
                        {lang === "fr" ? "Mots-clés détectés vs manquants" : "Matched vs missing keywords"}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {["Python", "React", "TypeScript", "Docker"].map((kw) => (
                          <span
                            key={kw}
                            className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[12px] font-medium text-emerald-700"
                          >
                            {kw}
                          </span>
                        ))}
                        {["PostgreSQL", "CI/CD"].map((kw) => (
                          <span
                            key={kw}
                            className="rounded-full bg-amber-50 px-2.5 py-0.5 text-[12px] font-medium text-amber-800"
                          >
                            + {kw}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className="rounded-xl border border-black/[0.06] bg-white p-3.5">
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-[#86868b]">
                        {lang === "fr" ? "Accroche générée à partir de votre CV" : "Tailored pitch from your resume"}
                      </p>
                      <p className="mt-1.5 text-[13px] leading-relaxed text-[#1d1d1f]">
                        {lang === "fr"
                          ? "« Actuellement en Bac+4 informatique avec une pratique concrète de Python, FastAPI et React, je souhaite rejoindre Alan pour contribuer dès le premier mois au développement de vos parcours santé… »"
                          : "“Currently completing my CS degree with hands-on experience in Python, FastAPI, and React, I am excited to join Alan and contribute immediately to your member-facing product…”"}
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Interactive Free ATS Match Check */}
        <section id="match-check" className="border-y border-black/[0.06] bg-[#f5f5f7] py-20">
          <div className="mx-auto max-w-5xl px-4 sm:px-6">
            <div className="mx-auto max-w-2xl text-center">
              <h2 className="text-3xl font-semibold tracking-[-0.03em] text-[#1d1d1f] sm:text-4xl">
                {lang === "fr"
                  ? "Testez l'adéquation de votre CV en 3 secondes."
                  : "Check your resume match in 3 seconds."}
              </h2>
              <p className="mt-3 text-[16px] text-[#6e6e73]">
                {lang === "fr"
                  ? "Sans inscription. Collez un extrait de votre CV et une offre pour voir ce qui manque."
                  : "No signup required. Paste a resume snippet and a job description to see what's missing."}
              </p>
            </div>

            <form
              onSubmit={runMatchCheck}
              className="mt-10 rounded-3xl border border-black/[0.06] bg-white p-6 sm:p-8"
            >
              <div className="grid gap-5 md:grid-cols-2">
                <div>
                  <label className="block text-[12px] font-medium text-[#6e6e73]">
                    {lang === "fr" ? "Votre CV / Compétences" : "Your Resume / Skills"}
                  </label>
                  <textarea
                    rows={4}
                    value={cvSample}
                    onChange={(e) => setCvSample(e.target.value)}
                    className="mt-1.5 w-full rounded-2xl border border-[#d2d2d7] bg-[#fbfbfd] p-3.5 text-[13px] text-[#1d1d1f] focus:border-[#0071e3] focus:bg-white focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-[12px] font-medium text-[#6e6e73]">
                    {lang === "fr" ? "Description de l'offre" : "Job Description"}
                  </label>
                  <textarea
                    rows={4}
                    value={jobSample}
                    onChange={(e) => setJobSample(e.target.value)}
                    className="mt-1.5 w-full rounded-2xl border border-[#d2d2d7] bg-[#fbfbfd] p-3.5 text-[13px] text-[#1d1d1f] focus:border-[#0071e3] focus:bg-white focus:outline-none"
                  />
                </div>
              </div>

              <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
                <span className="text-[12px] text-[#86868b]">
                  {lang === "fr"
                    ? "Analyse instantanée · Aucune donnée conservée"
                    : "Instant analysis · Nothing stored"}
                </span>
                <button
                  type="submit"
                  disabled={checking}
                  className="rounded-full bg-[#1d1d1f] px-6 py-2.5 text-[14px] font-medium text-white transition-colors hover:bg-black disabled:opacity-60"
                >
                  {checking
                    ? "..."
                    : lang === "fr"
                    ? "Analyser la compatibilité"
                    : "Run Match Check"}
                </button>
              </div>

              {matchResult && (
                <div className="mt-6 border-t border-black/[0.06] pt-6">
                  <div className="flex flex-wrap items-center justify-between gap-4">
                    <div>
                      <span className="text-[12px] font-semibold uppercase tracking-wider text-[#86868b]">
                        {lang === "fr" ? "Score de compatibilité" : "Match score"}
                      </span>
                      <p className="mt-0.5 text-[15px] font-medium text-[#1d1d1f]">
                        {matchResult.summary}
                      </p>
                    </div>
                    <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#0071e3] text-lg font-semibold text-white">
                      {matchResult.score}%
                    </div>
                  </div>

                  <div className="mt-5 grid gap-4 md:grid-cols-2">
                    <div className="rounded-2xl bg-[#f5f5f7] p-4">
                      <p className="text-[12px] font-semibold text-[#1d1d1f]">
                        {lang === "fr" ? "Mots-clés alignés" : "Matched keywords"}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {matchResult.matched_keywords.length > 0 ? (
                          matchResult.matched_keywords.map((k) => (
                            <span
                              key={k}
                              className="rounded-full bg-white px-2.5 py-0.5 text-[12px] font-medium text-emerald-700"
                            >
                              {k}
                            </span>
                          ))
                        ) : (
                          <span className="text-[12px] text-[#6e6e73]">—</span>
                        )}
                      </div>
                    </div>

                    <div className="rounded-2xl bg-[#f5f5f7] p-4">
                      <p className="text-[12px] font-semibold text-[#1d1d1f]">
                        {lang === "fr" ? "Mots-clés manquants" : "Missing keywords"}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {matchResult.missing_keywords.length > 0 ? (
                          matchResult.missing_keywords.map((k) => (
                            <span
                              key={k}
                              className="rounded-full bg-white px-2.5 py-0.5 text-[12px] font-medium text-amber-800"
                            >
                              {k}
                            </span>
                          ))
                        ) : (
                          <span className="text-[12px] text-emerald-700">
                            {lang === "fr" ? "Aucun manque majeur" : "No major gaps"}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>

                  <ul className="mt-4 space-y-1.5 text-[13px] text-[#6e6e73]">
                    {matchResult.tips.map((tip) => (
                      <li key={tip} className="flex items-start gap-2">
                        <Check className="mt-0.5 h-4 w-4 shrink-0 text-[#0071e3]" />
                        <span>{tip}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </form>
          </div>
        </section>

        {/* Editorial Bento Features */}
        <section id="features" className="mx-auto max-w-6xl px-4 py-24 sm:px-6">
          <div className="max-w-2xl">
            <h2 className="text-3xl font-semibold tracking-[-0.03em] text-[#1d1d1f] sm:text-4xl">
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

          <div className="mt-12 grid gap-5 md:grid-cols-3">
            <div className="rounded-3xl bg-[#f5f5f7] p-8">
              <span className="text-[12px] font-semibold uppercase tracking-wider text-[#86868b]">
                01 · Discovery
              </span>
              <h3 className="mt-3 text-xl font-semibold tracking-[-0.02em] text-[#1d1d1f]">
                {t("feat1Title")}
              </h3>
              <p className="mt-3 text-[15px] leading-relaxed text-[#6e6e73]">{t("feat1Desc")}</p>
            </div>

            <div className="rounded-3xl bg-[#f5f5f7] p-8">
              <span className="text-[12px] font-semibold uppercase tracking-wider text-[#86868b]">
                02 · Tailoring
              </span>
              <h3 className="mt-3 text-xl font-semibold tracking-[-0.02em] text-[#1d1d1f]">
                {t("feat2Title")}
              </h3>
              <p className="mt-3 text-[15px] leading-relaxed text-[#6e6e73]">{t("feat2Desc")}</p>
            </div>

            <div className="rounded-3xl bg-[#f5f5f7] p-8">
              <span className="text-[12px] font-semibold uppercase tracking-wider text-[#86868b]">
                03 · Autofill
              </span>
              <h3 className="mt-3 text-xl font-semibold tracking-[-0.02em] text-[#1d1d1f]">
                {t("feat3Title")}
              </h3>
              <p className="mt-3 text-[15px] leading-relaxed text-[#6e6e73]">{t("feat3Desc")}</p>
            </div>
          </div>
        </section>

        {/* Pricing */}
        <section id="pricing" className="border-t border-black/[0.06] bg-[#f5f5f7] py-24">
          <div className="mx-auto max-w-6xl px-4 sm:px-6">
            <div className="mx-auto max-w-xl text-center">
              <h2 className="text-3xl font-semibold tracking-[-0.03em] text-[#1d1d1f] sm:text-4xl">
                {t("pricingTitle")}
              </h2>
              <p className="mt-3 text-[16px] text-[#6e6e73]">{t("pricingSubtitle")}</p>
            </div>

            <div className="mt-12 grid gap-6 lg:grid-cols-3">
              {plans.map((p) => (
                <div
                  key={p.id}
                  className={`flex flex-col justify-between rounded-3xl p-8 ${
                    p.highlight
                      ? "border border-[#0071e3] bg-white shadow-sm"
                      : "border border-black/[0.06] bg-white"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <h3 className="text-xl font-semibold text-[#1d1d1f]">{p.name}</h3>
                      {p.highlight && (
                        <span className="rounded-full bg-[#eef6ff] px-2.5 py-0.5 text-[11px] font-semibold text-[#0071e3]">
                          {lang === "fr" ? "Populaire" : "Popular"}
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-[13px] text-[#6e6e73]">{p.desc}</p>
                    <div className="mt-5 flex items-baseline gap-1">
                      <span className="text-4xl font-semibold tracking-[-0.03em] text-[#1d1d1f]">
                        {p.price}
                      </span>
                      <span className="text-[13px] text-[#6e6e73]">{t("perMonth")}</span>
                    </div>
                    <ul className="mt-7 space-y-3">
                      {p.features.map((f) => (
                        <li key={f} className="flex items-start gap-2.5 text-[14px] text-[#1d1d1f]">
                          <Check className="mt-0.5 h-4 w-4 shrink-0 text-[#0071e3]" />
                          <span>{f}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <Link
                    href={user ? "/dashboard?tab=billing" : "/register"}
                    className={`mt-8 block rounded-full py-2.5 text-center text-[14px] font-medium transition-colors ${
                      p.highlight
                        ? "bg-[#0071e3] text-white hover:bg-[#0077ed]"
                        : "bg-[#f5f5f7] text-[#1d1d1f] hover:bg-[#e8e8ed]"
                    }`}
                  >
                    {user?.plan === p.id ? t("currentPlan") : t("choosePlan")}
                  </Link>
                </div>
              ))}
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-black/[0.06] bg-white py-8">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 text-[12px] text-[#86868b] sm:px-6">
          <span>JobBoot · {t("brandTag")}</span>
          <span>FR / EN · Chrome MV3 · Lever · Greenhouse · Ashby · WTTJ · LinkedIn</span>
        </div>
      </footer>
    </div>
  );
}
