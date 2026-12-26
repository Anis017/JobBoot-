"use client";

import { useState } from "react";
import { AlertCircle, Check, Sparkles, Wand2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useLang } from "@/lib/i18n";

interface MatchResult {
  score: number;
  summary: string;
  matched_keywords: string[];
  missing_keywords: string[];
  tips: string[];
}

export function AtsMatchChecker() {
  const { lang } = useLang();

  const presets = [
    {
      label: "Full-Stack",
      cvFr: "Étudiant Bac+4 en informatique. Compétences : Python, FastAPI, React, TypeScript, SQL, Docker, Git.",
      cvEn: "CS student. Skills: Python, FastAPI, React, TypeScript, SQL, Docker, Git.",
      jobFr: "Alternance Développeur Full-Stack Python / React. Stack : Python, FastAPI, React, TypeScript, PostgreSQL, Docker, Kubernetes, CI/CD.",
      jobEn: "Full-Stack Developer Python / React. Stack: Python, FastAPI, React, TypeScript, PostgreSQL, Docker, Kubernetes, CI/CD.",
    },
    {
      label: "Data / AI",
      cvFr: "Ingénieur Data junior. Compétences : Python, SQL, Pandas, Scikit-learn, PyTorch, Docker, Git.",
      cvEn: "Junior Data Engineer. Skills: Python, SQL, Pandas, Scikit-learn, PyTorch, Docker, Git.",
      jobFr: "Data Scientist / ML Engineer. Stack : Python, PyTorch, SQL, Airflow, dbt, Kubernetes, AWS.",
      jobEn: "Data Scientist / ML Engineer. Stack: Python, PyTorch, SQL, Airflow, dbt, Kubernetes, AWS.",
    },
    {
      label: "Backend",
      cvFr: "Développeur Backend. Compétences : Python, FastAPI, PostgreSQL, Redis, Docker, Git.",
      cvEn: "Backend Developer. Skills: Python, FastAPI, PostgreSQL, Redis, Docker, Git.",
      jobFr: "Backend Engineer. Stack : Python, FastAPI, PostgreSQL, Kafka, Docker, Kubernetes, CI/CD.",
      jobEn: "Backend Engineer. Stack: Python, FastAPI, PostgreSQL, Kafka, Docker, Kubernetes, CI/CD.",
    },
  ];

  const [cvSample, setCvSample] = useState(
    lang === "fr" ? presets[0].cvFr : presets[0].cvEn
  );
  const [jobSample, setJobSample] = useState(
    lang === "fr" ? presets[0].jobFr : presets[0].jobEn
  );
  const [matchResult, setMatchResult] = useState<MatchResult | null>(null);
  const [checking, setChecking] = useState(false);

  const applyPreset = (p: (typeof presets)[number]) => {
    setCvSample(lang === "fr" ? p.cvFr : p.cvEn);
    setJobSample(lang === "fr" ? p.jobFr : p.jobEn);
    setMatchResult(null);
  };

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
      const cvLow = cvSample.toLowerCase();
      const tokens = [
        "python",
        "fastapi",
        "react",
        "typescript",
        "sql",
        "postgresql",
        "docker",
        "kubernetes",
        "ci/cd",
        "git",
        "pytorch",
        "pandas",
        "airflow",
        "dbt",
        "aws",
        "redis",
        "kafka",
      ];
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

  const radius = 28;
  const circumference = 2 * Math.PI * radius;
  const scoreOffset = matchResult
    ? circumference - (matchResult.score / 100) * circumference
    : circumference;
  const scoreColor =
    !matchResult
      ? "#0071e3"
      : matchResult.score >= 75
      ? "#10b981"
      : matchResult.score >= 55
      ? "#f59e0b"
      : "#64748b";

  return (
    <section id="match-check" className="border-y border-black/[0.06] bg-[#f5f5f7] py-20 sm:py-24">
      <div className="mx-auto max-w-5xl px-4 sm:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-black/[0.07] bg-white px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-[#0071e3] shadow-soft">
            <Wand2 className="h-3.5 w-3.5" />
            {lang === "fr" ? "Démo interactive" : "Interactive demo"}
          </span>
          <h2 className="mt-3 text-3xl font-bold tracking-[-0.03em] text-[#1d1d1f] sm:text-4xl">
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
          className="mt-10 rounded-3xl border border-black/[0.07] bg-white p-6 shadow-card sm:p-8"
        >
          {/* Presets */}
          <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
            <span className="text-[12px] font-medium text-[#6e6e73]">
              {lang === "fr" ? "Exemples rapides :" : "Quick presets:"}
            </span>
            <div className="flex flex-wrap gap-1.5">
              {presets.map((p) => (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => applyPreset(p)}
                  className="rounded-full border border-black/[0.08] bg-[#f5f5f7] px-3 py-1 text-[12px] font-semibold text-[#1d1d1f] transition-colors hover:border-[#0071e3]/40 hover:bg-[#eef6ff] hover:text-[#0071e3]"
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid gap-5 md:grid-cols-2">
            <div>
              <label className="block text-[12px] font-semibold text-[#1d1d1f]">
                {lang === "fr" ? "Votre CV / Compétences" : "Your Resume / Skills"}
              </label>
              <textarea
                rows={4}
                value={cvSample}
                onChange={(e) => setCvSample(e.target.value)}
                className="mt-2 w-full rounded-2xl border border-[#d2d2d7] bg-[#fbfbfd] p-3.5 text-[13px] leading-relaxed text-[#1d1d1f] transition-all focus:border-[#0071e3] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#0071e3]/10"
              />
            </div>
            <div>
              <label className="block text-[12px] font-semibold text-[#1d1d1f]">
                {lang === "fr" ? "Description de l'offre" : "Job Description"}
              </label>
              <textarea
                rows={4}
                value={jobSample}
                onChange={(e) => setJobSample(e.target.value)}
                className="mt-2 w-full rounded-2xl border border-[#d2d2d7] bg-[#fbfbfd] p-3.5 text-[13px] leading-relaxed text-[#1d1d1f] transition-all focus:border-[#0071e3] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#0071e3]/10"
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
              className="inline-flex items-center gap-2 rounded-full bg-[#1d1d1f] px-6 py-2.5 text-[14px] font-semibold text-white shadow-sm transition-all hover:-translate-y-0.5 hover:bg-black disabled:opacity-60"
            >
              <Sparkles className="h-4 w-4 text-[#60a5fa]" />
              {checking
                ? lang === "fr"
                  ? "Analyse en cours..."
                  : "Analyzing..."
                : lang === "fr"
                ? "Analyser la compatibilité"
                : "Run Match Check"}
            </button>
          </div>

          {matchResult && (
            <div className="animate-fade-up mt-7 border-t border-black/[0.06] pt-7">
              <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-black/[0.05] bg-[#fbfbfd] p-4 sm:p-5">
                <div>
                  <span className="text-[11px] font-bold uppercase tracking-wider text-[#86868b]">
                    {lang === "fr" ? "Score de compatibilité ATS" : "ATS Match Score"}
                  </span>
                  <p className="mt-1 text-[16px] font-semibold text-[#1d1d1f]">
                    {matchResult.summary}
                  </p>
                </div>

                <div className="relative flex h-16 w-16 shrink-0 items-center justify-center">
                  <svg className="h-16 w-16 -rotate-90" viewBox="0 0 64 64">
                    <circle
                      cx="32"
                      cy="32"
                      r={radius}
                      fill="none"
                      stroke="#e5e7eb"
                      strokeWidth="5"
                    />
                    <circle
                      cx="32"
                      cy="32"
                      r={radius}
                      fill="none"
                      stroke={scoreColor}
                      strokeWidth="5"
                      strokeLinecap="round"
                      strokeDasharray={circumference}
                      strokeDashoffset={scoreOffset}
                      className="transition-all duration-700"
                    />
                  </svg>
                  <span className="tabular-nums absolute text-[15px] font-bold text-[#1d1d1f]">
                    {matchResult.score}%
                  </span>
                </div>
              </div>

              <div className="mt-5 grid gap-4 md:grid-cols-2">
                <div className="rounded-2xl border border-emerald-200/70 bg-emerald-50/40 p-4">
                  <p className="flex items-center gap-1.5 text-[12px] font-bold text-emerald-900">
                    <Check className="h-3.5 w-3.5 text-emerald-600" />
                    {lang === "fr" ? "Mots-clés alignés" : "Matched keywords"}
                  </p>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {matchResult.matched_keywords.length > 0 ? (
                      matchResult.matched_keywords.map((k) => (
                        <span
                          key={k}
                          className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 text-[12px] font-semibold text-emerald-700"
                        >
                          {k}
                        </span>
                      ))
                    ) : (
                      <span className="text-[12px] text-[#6e6e73]">—</span>
                    )}
                  </div>
                </div>

                <div className="rounded-2xl border border-amber-200/70 bg-amber-50/40 p-4">
                  <p className="flex items-center gap-1.5 text-[12px] font-bold text-amber-900">
                    <AlertCircle className="h-3.5 w-3.5 text-amber-600" />
                    {lang === "fr" ? "Mots-clés manquants" : "Missing keywords"}
                  </p>
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {matchResult.missing_keywords.length > 0 ? (
                      matchResult.missing_keywords.map((k) => (
                        <span
                          key={k}
                          className="rounded-full border border-amber-200 bg-white px-2.5 py-0.5 text-[12px] font-semibold text-amber-800"
                        >
                          + {k}
                        </span>
                      ))
                    ) : (
                      <span className="text-[12px] font-medium text-emerald-700">
                        {lang === "fr" ? "Aucun manque majeur" : "No major gaps"}
                      </span>
                    )}
                  </div>
                </div>
              </div>

              <ul className="mt-4 space-y-2 rounded-2xl border border-black/[0.05] bg-[#fbfbfd] p-4 text-[13px] text-[#1d1d1f]">
                {matchResult.tips.map((tip) => (
                  <li key={tip} className="flex items-start gap-2.5">
                    <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#eef6ff] text-[#0071e3]">
                      <Check className="h-3 w-3" />
                    </span>
                    <span>{tip}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </form>
      </div>
    </section>
  );
}
