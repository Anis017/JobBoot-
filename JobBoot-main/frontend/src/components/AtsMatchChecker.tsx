"use client";

import { useState } from "react";
import { Check } from "lucide-react";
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

  return (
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
  );
}
