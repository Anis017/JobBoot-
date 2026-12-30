"use client";

import { Copy, Mail, Sparkles } from "lucide-react";
import type { useLang } from "@/lib/i18n";
import type { JobOffer, TailoredApplication } from "@/lib/types";

interface TailorModalProps {
  lang: "fr" | "en";
  t: ReturnType<typeof useLang>["t"];
  job: JobOffer;
  onClose: () => void;
  tailorQuestions: string;
  setTailorQuestions: (val: string) => void;
  tailorResult: TailoredApplication | null;
  setTailorResult: (res: TailoredApplication | null) => void;
  tailoring: boolean;
  onRunTailor: () => void;
  downloadingCv: boolean;
  onDownloadTailoredCv: () => void;
  emailTo: string;
  setEmailTo: (val: string) => void;
  emailSending: boolean;
  onEmailApply: () => void;
  copiedField: string | null;
  onCopyText: (key: string, text: string) => void;
}

export function TailorModal({
  lang,
  t,
  job,
  onClose,
  tailorQuestions,
  setTailorQuestions,
  tailorResult,
  setTailorResult,
  tailoring,
  onRunTailor,
  downloadingCv,
  onDownloadTailoredCv,
  emailTo,
  setEmailTo,
  emailSending,
  onEmailApply,
  copiedField,
  onCopyText,
}: TailorModalProps) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1d1d1f]/45 p-4 backdrop-blur-sm">
      <div className="animate-fade-up max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-3xl border border-black/[0.08] bg-white p-6 shadow-window sm:p-7">
        <div className="flex items-start justify-between gap-4 border-b border-black/[0.06] pb-4">
          <div>
            <span className="inline-flex items-center gap-1 rounded-full bg-[#eef6ff] px-2.5 py-0.5 text-[11px] font-bold text-[#0071e3]">
              <Sparkles className="h-3 w-3" />
              AI Tailor & Apply
            </span>
            <h3 className="mt-2 text-lg font-bold tracking-tight text-[#1d1d1f]">
              {job.titre}
            </h3>
            <p className="text-[13px] font-medium text-[#6e6e73]">{job.entreprise}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full bg-[#f5f5f7] px-3 py-1.5 text-xs font-semibold text-[#6e6e73] transition-colors hover:bg-[#e5e5ea] hover:text-[#1d1d1f]"
          >
            ✕
          </button>
        </div>

        <div className="mt-4">
          <label className="block text-xs font-semibold text-slate-600">
            {lang === "fr"
              ? "Questions du formulaire ATS (1 par ligne)"
              : "ATS Screening Questions (1 per line)"}
          </label>
          <textarea
            rows={3}
            value={tailorQuestions}
            onChange={(e) => setTailorQuestions(e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-300 p-3 text-sm"
          />
          <div className="mt-3 flex flex-wrap gap-2.5">
            <button
              type="button"
              disabled={tailoring}
              onClick={onRunTailor}
              className="inline-flex items-center gap-2 rounded-full bg-[#0071e3] px-5 py-2 text-sm font-medium text-white hover:bg-[#0077ed] disabled:opacity-60"
            >
              <Sparkles className="h-4 w-4" />
              {tailoring ? "..." : t("tailorBtn")}
            </button>
            <button
              type="button"
              disabled={downloadingCv}
              onClick={onDownloadTailoredCv}
              className="inline-flex items-center gap-2 rounded-full border border-[#1d1d1f] bg-white px-5 py-2 text-sm font-medium text-[#1d1d1f] hover:bg-[#f5f5f7] disabled:opacity-60"
            >
              {downloadingCv
                ? "..."
                : lang === "fr"
                  ? "Télécharger CV adapté (PDF)"
                  : "Download Tailored CV (PDF)"}
            </button>
          </div>
        </div>

        {tailorResult && (
          <div className="mt-5 space-y-4 border-t border-black/[0.08] pt-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-[#0071e3]">
                {tailorResult.provider}
              </span>
            </div>

            {tailorResult.match_summary && (
              <div className="rounded-xl bg-[#f5f5f7] p-3 text-xs leading-relaxed text-[#1d1d1f]">
                <div className="font-semibold text-[#6e6e73]">{t("matchSummaryLabel")}</div>
                <p className="mt-1">{tailorResult.match_summary}</p>
              </div>
            )}

            {(tailorResult.missing_keywords || []).length > 0 && (
              <div>
                <div className="text-xs font-semibold text-[#6e6e73]">
                  {t("missingKeywordsLabel")}
                </div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {tailorResult.missing_keywords.map((kw: string) => (
                    <span
                      key={kw}
                      className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800"
                    >
                      + {kw}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {(tailorResult.cv_highlights || []).length > 0 && (
              <div className="rounded-xl border border-black/[0.06] bg-white p-3 text-xs">
                <div className="font-semibold text-[#6e6e73]">{t("cvHighlightsLabel")}</div>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[#1d1d1f]">
                  {tailorResult.cv_highlights.map((h: string) => (
                    <li key={h}>{h}</li>
                  ))}
                </ul>
              </div>
            )}

            <div>
              <div className="flex items-center justify-between">
                <label className="block text-xs font-semibold text-[#6e6e73]">
                  Lettre / Message
                </label>
                <button
                  type="button"
                  onClick={() => onCopyText("letter", tailorResult.cover_letter)}
                  className="inline-flex items-center gap-1 rounded-full bg-[#f5f5f7] px-2.5 py-1 text-[11px] font-semibold text-[#1d1d1f] hover:bg-[#e5e5ea]"
                >
                  <Copy className="h-3 w-3" />
                  {copiedField === "letter" ? (lang === "fr" ? "Copié !" : "Copied!") : (lang === "fr" ? "Copier" : "Copy")}
                </button>
              </div>
              <textarea
                rows={7}
                value={tailorResult.cover_letter}
                onChange={(e) =>
                  setTailorResult({ ...tailorResult, cover_letter: e.target.value })
                }
                className="mt-1 w-full rounded-xl border border-[#d2d2d7] p-3 text-sm text-[#1d1d1f] focus:border-[#0071e3] focus:outline-none"
              />
            </div>

            {(tailorResult.impact_brief || []).length > 0 && (
              <div className="rounded-2xl border border-[#0071e3]/20 bg-[#eef6ff]/50 p-3.5 text-xs dark:bg-[#0071e3]/10">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-[#0071e3]">
                    {lang === "fr" ? "🚀 Plan 30 jours (Impact Brief)" : "🚀 30-Day Impact Brief"}
                  </span>
                  <button
                    type="button"
                    onClick={() => onCopyText("brief", (tailorResult.impact_brief || []).join("\n"))}
                    className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-0.5 text-[11px] font-semibold text-[#0071e3] shadow-sm"
                  >
                    <Copy className="h-3 w-3" />
                    {copiedField === "brief" ? (lang === "fr" ? "Copié !" : "Copied!") : (lang === "fr" ? "Copier" : "Copy")}
                  </button>
                </div>
                <ul className="mt-2 list-disc space-y-1 pl-4 text-[#1d1d1f]">
                  {(tailorResult.impact_brief || []).map((item: string) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            )}

            {tailorResult.outreach_dm && (
              <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-3.5 text-xs dark:border-indigo-500/30 dark:bg-indigo-950/30">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-indigo-700 dark:text-indigo-300">
                    {lang === "fr" ? "🎯 DM Direct Manager / Recruteur (LinkedIn)" : "🎯 Hiring Manager Cold DM (LinkedIn)"}
                  </span>
                  <button
                    type="button"
                    onClick={() => onCopyText("dm", tailorResult.outreach_dm || "")}
                    className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700 shadow-sm"
                  >
                    <Copy className="h-3 w-3" />
                    {copiedField === "dm" ? (lang === "fr" ? "Copié !" : "Copied!") : (lang === "fr" ? "Copier" : "Copy")}
                  </button>
                </div>
                <p className="mt-2 leading-relaxed text-[#1d1d1f]">{tailorResult.outreach_dm}</p>
              </div>
            )}

            {(tailorResult.interview_questions || []).length > 0 && (
              <div className="rounded-xl bg-[#f5f5f7] p-3 text-xs">
                <div className="font-semibold text-[#6e6e73]">{t("interviewPrepLabel")}</div>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[#1d1d1f]">
                  {tailorResult.interview_questions.map((q: string) => (
                    <li key={q}>{q}</li>
                  ))}
                </ul>
              </div>
            )}

            {Object.keys(tailorResult.screening_answers || {}).length > 0 && (
              <div className="space-y-2 rounded-xl bg-[#f5f5f7] p-3 text-xs">
                {Object.entries(tailorResult.screening_answers).map(([q, ans]) => (
                  <div key={q}>
                    <div className="font-semibold text-[#1d1d1f]">{q}</div>
                    <div className="text-[#6e6e73]">{String(ans)}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="mt-5 border-t border-slate-200 pt-4">
          <label className="block text-xs font-semibold text-slate-600">
            {t("emailApplyBtn")} (SMTP / Dry-Run)
          </label>
          <div className="mt-1.5 flex flex-wrap gap-2">
            <input
              type="email"
              placeholder="recrutement@entreprise.fr"
              value={emailTo}
              onChange={(e) => setEmailTo(e.target.value)}
              className="flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="button"
              disabled={emailSending || !emailTo.trim()}
              onClick={onEmailApply}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              <Mail className="h-4 w-4" />
              {emailSending ? "..." : t("emailApplyBtn")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
