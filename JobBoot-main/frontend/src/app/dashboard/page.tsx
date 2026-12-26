"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  Bell,
  Briefcase,
  CheckCircle2,
  Copy,
  CreditCard,
  Crown,
  ExternalLink,
  FileUp,
  ListChecks,
  Mail,
  RefreshCw,
  Rocket,
  Search,
  Shield,
  Sparkles,
  ShieldCheck,
  Trash2,
  User,
} from "lucide-react";
import { Navbar } from "@/components/Navbar";
import { API_URL, apiFetch } from "@/lib/api";
import { useLang } from "@/lib/i18n";
import type {
  AdminAnalytics,
  AdminOverview,
  ApplicationRecord,
  ApplicationsResponse,
  AuthUser,
  CandidateProfile,
  CheckoutResponse,
  DiscoverResponse,
  EmailApplyResponse,
  FreshnessResponse,
  JobOffer,
  JobsResponse,
  MfaSetupResponse,
  RotateKeyResponse,
  SessionsResponse,
  TailoredApplication,
} from "@/lib/types";

type TabId = "jobs" | "applications" | "profile" | "billing" | "admin";

export default function DashboardPage() {
  const { lang, t } = useLang();
  const router = useRouter();

  const [tab, setTab] = useState<TabId>("jobs");
  const [user, setUser] = useState<AuthUser | null>(null);
  const [profile, setProfile] = useState<CandidateProfile | null>(null);
  const [jobs, setJobs] = useState<JobOffer[]>([]);
  const [jobsTotal, setJobsTotal] = useState(0);
  const [loadingMoreJobs, setLoadingMoreJobs] = useState(false);
  const [apps, setApps] = useState<ApplicationRecord[]>([]);
  const [adminData, setAdminData] = useState<AdminOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  // Job filters & discovery
  const [minScore, setMinScore] = useState(0);
  const [searchText, setSearchText] = useState("");
  const [discovering, setDiscovering] = useState(false);
  const [checkingFreshness, setCheckingFreshness] = useState(false);
  const [freshExtKey, setFreshExtKey] = useState("");
  const [appsTotal, setAppsTotal] = useState(0);
  const [loadingMoreApps, setLoadingMoreApps] = useState(false);
  const [deletingJobId, setDeletingJobId] = useState<number | null>(null);
  const [analytics, setAnalytics] = useState<AdminAnalytics | null>(null);
  const [sessions, setSessions] = useState<SessionsResponse["sessions"]>([]);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [emailPassword, setEmailPassword] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [mfaSetup, setMfaSetup] = useState<MfaSetupResponse | null>(null);
  const [mfaConfirmCode, setMfaConfirmCode] = useState("");
  const [mfaDisablePassword, setMfaDisablePassword] = useState("");
  const [mfaDisableCode, setMfaDisableCode] = useState("");
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");
  const [testingAlert, setTestingAlert] = useState(false);

  // AI Tailor Modal state
  const [selectedJob, setSelectedJob] = useState<JobOffer | null>(null);
  const [tailorQuestions, setTailorQuestions] = useState(
    "Quel est votre rythme d'alternance ?\nQuelle est votre date de disponibilité ?"
  );
  const [tailorResult, setTailorResult] = useState<TailoredApplication | null>(null);
  const [tailoring, setTailoring] = useState(false);
  const [downloadingCv, setDownloadingCv] = useState(false);

  // Email Apply state
  const [emailTo, setEmailTo] = useState("");
  const [emailSending, setEmailSending] = useState(false);

  // Profile form strings
  const [targetRolesInput, setTargetRolesInput] = useState("");
  const [keywordsInput, setKeywordsInput] = useState("");
  const [negKeywordsInput, setNegKeywordsInput] = useState("");
  const [targetCompaniesInput, setTargetCompaniesInput] = useState("");
  const [excludedCompaniesInput, setExcludedCompaniesInput] = useState("");

  const syncProfileForm = (p: CandidateProfile) => {
    setProfile(p);
    setTargetRolesInput((p.target_roles || []).join(", "));
    setKeywordsInput((p.positive_keywords || []).join(", "));
    setNegKeywordsInput((p.negative_keywords || []).join(", "));
    setTargetCompaniesInput((p.target_companies || []).join(", "));
    setExcludedCompaniesInput((p.excluded_companies || []).join(", "));
  };

  const loadAll = useCallback(async () => {
    try {
      const [meRes, profRes, jobsRes, appsRes] = await Promise.all([
        apiFetch<AuthUser>("/api/auth/me"),
        apiFetch<CandidateProfile>("/api/profile"),
        apiFetch<JobsResponse>("/api/jobs?limit=100&offset=0"),
        apiFetch<ApplicationsResponse>("/api/applications?limit=500&offset=0"),
      ]);
      setUser(meRes);
      syncProfileForm(profRes);
      setJobs(jobsRes.jobs || []);
      setJobsTotal(jobsRes.total ?? (jobsRes.jobs || []).length);
      setApps(appsRes.applications || []);
      setAppsTotal(appsRes.total ?? (appsRes.applications || []).length);
      try {
        const sess = await apiFetch<SessionsResponse>("/api/auth/sessions");
        setSessions(sess.sessions || []);
      } catch {
        setSessions([]);
      }
      if (meRes.is_owner) {
        const [adm, ana] = await Promise.all([
          apiFetch<AdminOverview>("/api/admin/overview").catch(() => null),
          apiFetch<AdminAnalytics>("/api/admin/analytics").catch(() => null),
        ]);
        setAdminData(adm);
        setAnalytics(ana);
      }
    } catch {
      router.push("/login");
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const tabParam = params.get("tab") as TabId | null;
      if (tabParam && ["jobs", "applications", "profile", "billing", "admin"].includes(tabParam)) {
        setTab(tabParam);
      }
    }
    loadAll();
  }, [loadAll]);

  // Recherche/filtre cote serveur (SQL) avec debounce : la liste affichee
  // est deja filtree par l'API, plus de filtrage client sur la page chargee.
  const jobsQueryString = useCallback(
    (offset: number) => {
      const params = new URLSearchParams({ limit: "100", offset: String(offset) });
      if (searchText.trim()) params.set("search", searchText.trim());
      if (minScore > 0) params.set("min_score", String(minScore));
      return params.toString();
    },
    [searchText, minScore]
  );

  const firstSearchRun = useRef(true);
  useEffect(() => {
    if (firstSearchRun.current) {
      firstSearchRun.current = false;
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const res = await apiFetch<JobsResponse>(`/api/jobs?${jobsQueryString(0)}`);
        setJobs(res.jobs || []);
        setJobsTotal(res.total ?? (res.jobs || []).length);
      } catch {
        // Erreur transitoire : on conserve la liste courante.
      }
    }, 400);
    return () => clearTimeout(timer);
  }, [searchText, minScore, jobsQueryString]);

  const filteredJobs = jobs;

  const showNotice = (msg: string) => {
    setError("");
    setNotice(msg);
    setTimeout(() => setNotice(""), 5000);
  };

  const showError = (err: unknown) => {
    setError(err instanceof Error ? err.message : String(err));
  };

  const handleDiscover = async () => {
    setDiscovering(true);
    setError("");
    try {
      const res = await apiFetch<DiscoverResponse>("/api/jobs/discover", {
        method: "POST",
        body: JSON.stringify({ max_queries: 3 }),
      });
      let finalRun: Pick<DiscoverResponse, "status" | "total_raw" | "total_saved"> = res;
      if (res.queue_mode === "async") {
        // Suivi d'avancement : polling du run jusqu'à completion/échec (max ~2 min)
        for (let i = 0; i < 40; i++) {
          await new Promise((r) => setTimeout(r, 3000));
          const stateRes = await apiFetch<JobsResponse>("/api/jobs?limit=1&offset=0");
          const run = (stateRes.recent_runs || []).find((r) => r.id === res.run_id);
          if (!run || run.status === "completed" || run.status === "failed") {
            finalRun = run || res;
            break;
          }
        }
      }
      await loadAll();
      showNotice(
        finalRun.status === "failed"
          ? lang === "fr"
            ? "La veille a échoué. Réessayez dans quelques instants."
            : "Discovery failed. Please retry in a few moments."
          : lang === "fr"
            ? `Veille terminée : ${finalRun.total_saved || 0} nouvelle(s) offre(s) enregistrée(s) sur ${finalRun.total_raw || 0} scrapées.`
            : `Discovery complete: ${finalRun.total_saved || 0} new jobs saved out of ${finalRun.total_raw || 0} scraped.`
      );
    } catch (err) {
      showError(err);
    } finally {
      setDiscovering(false);
    }
  };

  const handleLoadMoreJobs = async () => {
    setLoadingMoreJobs(true);
    try {
      const res = await apiFetch<JobsResponse>(`/api/jobs?${jobsQueryString(jobs.length)}`);
      const existingIds = new Set(jobs.map((j) => j.id));
      setJobs([...jobs, ...(res.jobs || []).filter((j) => !existingIds.has(j.id))]);
      setJobsTotal(res.total ?? jobsTotal);
    } catch (err) {
      showError(err);
    } finally {
      setLoadingMoreJobs(false);
    }
  };

  const handleCheckFreshness = async () => {
    setCheckingFreshness(true);
    setError("");
    try {
      const res = await apiFetch<FreshnessResponse>("/api/jobs/check-freshness?limit=30", {
        method: "POST",
      });
      await loadAll();
      showNotice(
        lang === "fr"
          ? `Fraîcheur vérifiée : ${res.checked} offre(s) contrôlée(s), ${res.expired} expirée(s) retirée(s), ${res.unknown} indéterminée(s).`
          : `Freshness checked: ${res.checked} job(s) checked, ${res.expired} expired removed, ${res.unknown} unknown.`
      );
    } catch (err) {
      showError(err);
    } finally {
      setCheckingFreshness(false);
    }
  };

  const handleOpenTailor = (job: JobOffer) => {
    setSelectedJob(job);
    setTailorResult(null);
    setEmailTo(job.recruiter_email || "");
  };

  const handleRunTailor = async () => {
    if (!selectedJob) return;
    setTailoring(true);
    setError("");
    try {
      const qs = tailorQuestions
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await apiFetch<TailoredApplication>(`/api/jobs/${selectedJob.id}/tailor`, {
        method: "POST",
        body: JSON.stringify({ questions: qs, lang }),
      });
      setTailorResult(res);
      await loadAll();
    } catch (err) {
      showError(err);
    } finally {
      setTailoring(false);
    }
  };

  const handleDownloadTailoredCv = async () => {
    if (!selectedJob) return;
    setDownloadingCv(true);
    setError("");
    try {
      const qs = tailorQuestions
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await fetch(`${API_URL}/api/jobs/${selectedJob.id}/tailored-cv`, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ questions: qs, lang }),
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `CV_${(selectedJob.entreprise || "JobBoot").replace(/[^a-zA-Z0-9_-]/g, "_")}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      showNotice(lang === "fr" ? "CV adapté téléchargé (PDF)." : "Tailored CV downloaded (PDF).");
    } catch (err) {
      showError(err);
    } finally {
      setDownloadingCv(false);
    }
  };

  const handleEmailApply = async () => {
    if (!selectedJob || !emailTo.trim()) return;
    setEmailSending(true);
    setError("");
    try {
      const res = await apiFetch<EmailApplyResponse>(`/api/jobs/${selectedJob.id}/apply-email`, {
        method: "POST",
        body: JSON.stringify({
          to_email: emailTo.trim(),
          subject: tailorResult?.email_subject || undefined,
          body: tailorResult?.cover_letter || undefined,
          lang,
        }),
      });
      await loadAll();
      showNotice(`${res.delivery.status.toUpperCase()}: ${res.delivery.message}`);
    } catch (err) {
      showError(err);
    } finally {
      setEmailSending(false);
    }
  };

  const handleTrackJob = async (job: JobOffer, statusVal = "saved") => {
    try {
      await apiFetch("/api/applications", {
        method: "POST",
        body: JSON.stringify({
          job_id: job.id,
          titre: job.titre,
          entreprise: job.entreprise,
          url: job.url,
          channel: "manual",
          status: statusVal,
          cover_letter: tailorResult?.cover_letter || "",
          answers: tailorResult?.screening_answers || {},
        }),
      });
      await loadAll();
      showNotice(lang === "fr" ? "Candidature ajoutée au suivi." : "Added to application tracker.");
    } catch (err) {
      showError(err);
    }
  };

  const handleUpdateAppStatus = async (appId: number, statusVal: string) => {
    try {
      await apiFetch(`/api/applications/${appId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: statusVal }),
      });
      await loadAll();
    } catch (err) {
      showError(err);
    }
  };

  const handleDeleteApp = async (appId: number) => {
    try {
      await apiFetch(`/api/applications/${appId}`, { method: "DELETE" });
      await loadAll();
    } catch (err) {
      showError(err);
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!profile) return;
    const splitCsv = (v: string) =>
      v
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean);

    try {
      const updated = await apiFetch<CandidateProfile>("/api/profile", {
        method: "PUT",
        body: JSON.stringify({
          full_name: profile.full_name,
          phone: profile.phone,
          location: profile.location,
          linkedin_url: profile.linkedin_url,
          school: profile.school,
          education_level: profile.education_level,
          study_rhythm: profile.study_rhythm,
          availability_date: profile.availability_date,
          contract_duration: profile.contract_duration,
          work_authorization: profile.work_authorization,
          level: profile.level,
          min_score: Number(profile.min_score || 40),
          ignore_non_alternance: Boolean(profile.ignore_non_alternance),
          daily_digest_enabled: Boolean(profile.daily_digest_enabled ?? true),
          target_roles: splitCsv(targetRolesInput),
          positive_keywords: splitCsv(keywordsInput),
          negative_keywords: splitCsv(negKeywordsInput),
          target_companies: splitCsv(targetCompaniesInput),
          excluded_companies: splitCsv(excludedCompaniesInput),
        }),
      });
      syncProfileForm(updated);
      await loadAll();
      showNotice(lang === "fr" ? "Profil enregistré." : "Profile saved.");
    } catch (err) {
      showError(err);
    }
  };

  const handleUploadFile = async (endpoint: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      await apiFetch(endpoint, { method: "POST", body: fd });
      await loadAll();
      showNotice(lang === "fr" ? "Fichier importé avec succès." : "File imported successfully.");
    } catch (err) {
      showError(err);
    }
  };

  const handleCheckout = async (plan: "pro" | "turbo") => {
    try {
      const res = await apiFetch<CheckoutResponse>("/api/billing/checkout", {
        method: "POST",
        body: JSON.stringify({ plan }),
      });
      if (res.mode === "dev_test") {
        await apiFetch("/api/billing/dev-activate", {
          method: "POST",
          body: JSON.stringify({ plan }),
        });
        await loadAll();
        showNotice(`Dev checkout activated: ${plan.toUpperCase()}`);
      } else if (res.url) {
        window.location.href = res.url;
      }
    } catch (err) {
      showError(err);
    }
  };

  const handleRotateKey = async () => {
    try {
      const res = await apiFetch<RotateKeyResponse>("/api/auth/rotate-extension-key", { method: "POST" });
      setFreshExtKey(res.extension_api_key);
      await loadAll();
      showNotice(lang === "fr" ? "Nouvelle clé d'extension générée. Copiez-la maintenant : elle ne sera plus affichée." : "New extension key generated. Copy it now: it will not be shown again.");
    } catch (err) {
      showError(err);
    }
  };

  const handleDeleteAccount = async () => {
    if (!deletePassword) return;
    try {
      await apiFetch("/api/auth/me", {
        method: "DELETE",
        body: JSON.stringify({ password: deletePassword }),
      });
      router.push("/register");
    } catch (err) {
      showError(err);
    }
  };

  const handleLoadMoreApps = async () => {
    setLoadingMoreApps(true);
    try {
      const res = await apiFetch<ApplicationsResponse>(`/api/applications?limit=500&offset=${apps.length}`);
      const existingIds = new Set(apps.map((a) => a.id));
      setApps([...apps, ...(res.applications || []).filter((a) => !existingIds.has(a.id))]);
      setAppsTotal(res.total ?? appsTotal);
    } catch (err) {
      showError(err);
    } finally {
      setLoadingMoreApps(false);
    }
  };

  const handleDeleteJob = async (job: JobOffer) => {
    const confirmed = window.confirm(
      lang === "fr"
        ? `Supprimer définitivement « ${job.titre} » de votre liste ?`
        : `Permanently remove "${job.titre}" from your list?`
    );
    if (!confirmed) return;
    setDeletingJobId(job.id);
    try {
      await apiFetch(`/api/jobs/${job.id}`, { method: "DELETE" });
      setJobs(jobs.filter((j) => j.id !== job.id));
      setJobsTotal(Math.max(0, jobsTotal - 1));
    } catch (err) {
      showError(err);
    } finally {
      setDeletingJobId(null);
    }
  };

  const handleResendVerification = async () => {
    try {
      await apiFetch("/api/auth/resend-verification", { method: "POST", body: JSON.stringify({}) });
      showNotice(
        lang === "fr"
          ? "Lien de vérification renvoyé (si SMTP configuré)."
          : "Verification link resent (if SMTP is configured)."
      );
    } catch (err) {
      showError(err);
    }
  };

  const handleChangePassword = async () => {
    try {
      await apiFetch("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setCurrentPassword("");
      setNewPassword("");
      await loadAll();
      showNotice(lang === "fr" ? "Mot de passe modifié. Autres appareils déconnectés." : "Password changed. Other devices signed out.");
    } catch (err) {
      showError(err);
    }
  };

  const handleChangeEmail = async () => {
    try {
      await apiFetch("/api/auth/change-email", {
        method: "POST",
        body: JSON.stringify({ password: emailPassword, new_email: newEmail }),
      });
      setEmailPassword("");
      setNewEmail("");
      await loadAll();
      showNotice(
        lang === "fr"
          ? "Email modifié. Vérifiez votre nouvelle adresse via le lien envoyé."
          : "Email changed. Verify your new address via the sent link."
      );
    } catch (err) {
      showError(err);
    }
  };

  const handleMfaSetup = async () => {
    try {
      const res = await apiFetch<MfaSetupResponse>("/api/auth/mfa/setup", { method: "POST", body: JSON.stringify({}) });
      setMfaSetup(res);
    } catch (err) {
      showError(err);
    }
  };

  const handleMfaConfirm = async () => {
    try {
      await apiFetch("/api/auth/mfa/confirm", {
        method: "POST",
        body: JSON.stringify({ code: mfaConfirmCode }),
      });
      setMfaSetup(null);
      setMfaConfirmCode("");
      await loadAll();
      showNotice(lang === "fr" ? "Double authentification activée." : "Two-factor authentication enabled.");
    } catch (err) {
      showError(err);
    }
  };

  const handleMfaDisable = async () => {
    try {
      await apiFetch("/api/auth/mfa/disable", {
        method: "POST",
        body: JSON.stringify({ password: mfaDisablePassword, code: mfaDisableCode }),
      });
      setMfaDisablePassword("");
      setMfaDisableCode("");
      await loadAll();
      showNotice(lang === "fr" ? "Double authentification désactivée." : "Two-factor authentication disabled.");
    } catch (err) {
      showError(err);
    }
  };

  const handleRevokeSession = async (jti: string) => {
    try {
      await apiFetch(`/api/auth/sessions/${jti}`, { method: "DELETE" });
      setSessions(sessions.filter((s) => s.jti !== jti));
      showNotice(lang === "fr" ? "Session révoquée." : "Session revoked.");
    } catch (err) {
      showError(err);
    }
  };

  const handleTestAlert = async () => {
    setTestingAlert(true);
    try {
      await apiFetch("/api/profile/test-alert", { method: "POST" });
      showNotice(
        lang === "fr"
          ? "Alerte de test envoyée ! Vérifiez votre Discord / Slack / Telegram."
          : "Test alert sent! Check your Discord / Slack / Telegram."
      );
    } catch (err) {
      showError(err);
    } finally {
      setTestingAlert(false);
    }
  };

  if (loading || !user || !profile) {
    return (
      <div className="min-h-screen bg-[#f5f5f7]">
        <Navbar />
        <div className="p-12 text-center text-sm text-[#6e6e73]">Loading JobBoot...</div>
      </div>
    );
  }

  const usage = user.usage;

  const onboardingSteps = [
    {
      done: Boolean(profile.cv_filename || profile.has_cv),
      fr: "Importez votre CV (PDF)",
      en: "Upload your CV (PDF)",
    },
    {
      done: Boolean(profile.phone || profile.location),
      fr: "Complétez les bases de votre profil (téléphone / ville)",
      en: "Fill in your profile basics (phone / city)",
    },
    {
      done: jobsTotal > 0 || usage.used.scrapes_today > 0,
      fr: "Lancez votre première veille",
      en: "Run your first job discovery",
    },
  ];
  const showOnboarding = onboardingSteps.some((s) => !s.done);

  const completedOnboarding = onboardingSteps.filter((s) => s.done).length;
  const tabIcons: Record<TabId, React.ReactNode> = {
    jobs: <Briefcase className="h-4 w-4" />,
    applications: <ListChecks className="h-4 w-4" />,
    profile: <User className="h-4 w-4" />,
    billing: <CreditCard className="h-4 w-4" />,
    admin: <Shield className="h-4 w-4" />,
  };

  const aiQuotaPercent = usage.unlimited
    ? 100
    : Math.min(
        100,
        Math.round(
          (usage.used.ai_tailorings_this_month /
            Math.max(1, usage.limits.ai_tailorings_per_month)) *
            100
        )
      );

  return (
    <div className="min-h-screen bg-[#f5f5f7] pb-20 text-[#1d1d1f]">
      <Navbar user={user} />

      <div className="mx-auto max-w-7xl px-4 pt-7 sm:px-6">
        {/* Top Summary Bar */}
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-soft transition-shadow hover:shadow-card">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-semibold text-[#6e6e73]">Plan</span>
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-amber-50 text-amber-600">
                <Crown className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-2 flex items-center gap-2 text-xl font-bold tracking-tight text-[#1d1d1f]">
              {user.is_owner ? t("ownerBadge") : user.plan.toUpperCase()}
            </div>
          </div>

          <div className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-soft transition-shadow hover:shadow-card">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-semibold text-[#6e6e73]">
                {lang === "fr" ? "Offres détectées" : "Matched Jobs"}
              </span>
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#eef6ff] text-[#0071e3]">
                <Briefcase className="h-4 w-4" />
              </span>
            </div>
            <div className="tabular-nums mt-2 text-2xl font-bold tracking-tight text-[#1d1d1f]">
              {jobs.length}
            </div>
          </div>

          <div className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-soft transition-shadow hover:shadow-card">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-semibold text-[#6e6e73]">
                {lang === "fr" ? "Candidatures suivies" : "Applications"}
              </span>
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600">
                <ListChecks className="h-4 w-4" />
              </span>
            </div>
            <div className="tabular-nums mt-2 text-2xl font-bold tracking-tight text-[#1d1d1f]">
              {apps.length}
            </div>
          </div>

          <div className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-soft transition-shadow hover:shadow-card">
            <div className="flex items-center justify-between">
              <span className="text-[12px] font-semibold text-[#6e6e73]">
                {lang === "fr" ? "Générations IA (mois)" : "AI Tailorings (mo)"}
              </span>
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                <Sparkles className="h-4 w-4" />
              </span>
            </div>
            <div className="tabular-nums mt-2 text-2xl font-bold tracking-tight text-[#1d1d1f]">
              {usage.used.ai_tailorings_this_month}{" "}
              <span className="text-sm font-medium text-[#86868b]">
                / {usage.unlimited ? "∞" : usage.limits.ai_tailorings_per_month}
              </span>
            </div>
            {!usage.unlimited && (
              <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-[#f5f5f7]">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-[#0071e3] to-indigo-600 transition-all duration-500"
                  style={{ width: `${aiQuotaPercent}%` }}
                />
              </div>
            )}
          </div>
        </div>

        {notice && (
          <div className="mt-4 flex items-center gap-2.5 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800 shadow-soft">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
            {notice}
          </div>
        )}
        {error && (
          <div className="mt-4 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700 shadow-soft">
            {error}
          </div>
        )}

        {user.email_verified === false && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800 shadow-soft">
            <span>
              {lang === "fr"
                ? "Votre email n'est pas encore confirmé — vérifiez votre boîte mail (lien envoyé à l'inscription)."
                : "Your email is not verified yet — check your inbox (link sent at sign-up)."}
            </span>
            <button
              type="button"
              onClick={handleResendVerification}
              className="rounded-full border border-amber-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-amber-800 transition-colors hover:bg-amber-100"
            >
              {lang === "fr" ? "Renvoyer le lien" : "Resend link"}
            </button>
          </div>
        )}

        {/* Navigation Tabs */}
        <div className="mt-7 inline-flex flex-wrap gap-1.5 rounded-2xl border border-black/[0.06] bg-white p-1.5 shadow-soft">
          {(
            [
              ["jobs", t("tabJobs")],
              ["applications", t("tabApps")],
              ["profile", t("tabProfile")],
              ["billing", t("tabBilling")],
              ...(user.is_owner ? [["admin", t("tabAdmin")]] : []),
            ] as [TabId, string][]
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-[13px] font-semibold transition-all ${
                tab === id
                  ? "bg-[#1d1d1f] text-white shadow-sm"
                  : "text-[#6e6e73] hover:bg-[#f5f5f7] hover:text-[#1d1d1f]"
              }`}
            >
              {tabIcons[id]}
              <span>{label}</span>
              {id === "jobs" && jobs.length > 0 && (
                <span
                  className={`tabular-nums rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                    tab === id ? "bg-white/20 text-white" : "bg-[#f5f5f7] text-[#6e6e73]"
                  }`}
                >
                  {jobs.length}
                </span>
              )}
              {id === "applications" && apps.length > 0 && (
                <span
                  className={`tabular-nums rounded-full px-1.5 py-0.5 text-[10px] font-bold ${
                    tab === id ? "bg-white/20 text-white" : "bg-[#f5f5f7] text-[#6e6e73]"
                  }`}
                >
                  {apps.length}
                </span>
              )}
            </button>
          ))}
        </div>

        {/* TAB 1: JOBS & AI */}
        {tab === "jobs" && (
          <div className="mt-6 space-y-5">
            {showOnboarding && (
              <div className="rounded-3xl border border-[#0071e3]/20 bg-gradient-to-br from-white to-[#eef6ff]/50 p-6 shadow-soft">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-[15px] font-bold text-[#1d1d1f]">
                    {lang === "fr" ? "Pour bien démarrer" : "Get started"}
                  </h2>
                  <span className="tabular-nums rounded-full bg-[#eef6ff] px-3 py-1 text-[11px] font-bold text-[#0071e3]">
                    {completedOnboarding} / {onboardingSteps.length}
                  </span>
                </div>
                <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-black/[0.06]">
                  <div
                    className="h-full rounded-full bg-[#0071e3] transition-all duration-500"
                    style={{ width: `${(completedOnboarding / onboardingSteps.length) * 100}%` }}
                  />
                </div>
                <ul className="mt-4 grid gap-2.5 text-[13px] sm:grid-cols-3">
                  {onboardingSteps.map((step) => (
                    <li
                      key={step.fr}
                      className={`flex items-center gap-2.5 rounded-2xl border p-3 ${
                        step.done
                          ? "border-emerald-200/70 bg-emerald-50/50 text-[#6e6e73]"
                          : "border-black/[0.06] bg-white text-[#1d1d1f]"
                      }`}
                    >
                      <span
                        aria-hidden="true"
                        className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                          step.done ? "bg-emerald-500 text-white" : "bg-[#f5f5f7] text-[#86868b]"
                        }`}
                      >
                        {step.done ? "✓" : "•"}
                      </span>
                      <span className={step.done ? "line-through" : "font-medium"}>
                        {lang === "fr" ? step.fr : step.en}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-black/[0.06] bg-white p-4 shadow-soft">
              <div className="flex flex-wrap items-center gap-3">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#86868b]" />
                  <input
                    type="text"
                    placeholder={t("searchPlaceholder")}
                    value={searchText}
                    onChange={(e) => setSearchText(e.target.value)}
                    className="w-64 rounded-xl border border-[#d2d2d7] bg-[#fbfbfd] py-2 pl-9 pr-3 text-sm text-[#1d1d1f] transition-all focus:border-[#0071e3] focus:bg-white focus:outline-none focus:ring-4 focus:ring-[#0071e3]/10"
                  />
                </div>
                <label className="flex items-center gap-2 text-[13px] font-medium text-[#6e6e73]">
                  {t("minScore")}:
                  <input
                    type="number"
                    min={0}
                    max={100}
                    value={minScore}
                    onChange={(e) => setMinScore(Number(e.target.value))}
                    className="tabular-nums w-20 rounded-xl border border-[#d2d2d7] bg-[#fbfbfd] px-2.5 py-1.5 text-sm text-[#1d1d1f] focus:border-[#0071e3] focus:bg-white focus:outline-none"
                  />
                </label>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={checkingFreshness}
                  onClick={handleCheckFreshness}
                  className="inline-flex items-center gap-2 rounded-full border border-black/[0.1] bg-white px-4 py-2 text-[13px] font-semibold text-[#1d1d1f] shadow-soft transition-colors hover:bg-[#f5f5f7] disabled:opacity-60"
                >
                  <ShieldCheck className="h-4 w-4 text-emerald-600" />
                  {checkingFreshness ? t("checkingFreshness") : t("freshnessBtn")}
                </button>
                <button
                  type="button"
                  disabled={discovering}
                  onClick={handleDiscover}
                  className="inline-flex items-center gap-2 rounded-full bg-[#0071e3] px-5 py-2 text-[13px] font-semibold text-white shadow-glow transition-all hover:bg-[#0077ed] disabled:opacity-60"
                >
                  <RefreshCw className={`h-4 w-4 ${discovering ? "animate-spin" : ""}`} />
                  {discovering ? t("discovering") : t("discoverBtn")}
                </button>
              </div>
            </div>

            {filteredJobs.length === 0 ? (
              <div className="rounded-3xl border border-dashed border-black/[0.12] bg-white p-14 text-center text-sm text-[#6e6e73]">
                {lang === "fr"
                  ? "Aucune offre pour le moment. Configurez votre Profil & CV puis lancez une veille."
                  : "No jobs yet. Set up your Profile & Resume, then run Job Discovery."}
              </div>
            ) : (
              <div className="grid gap-3.5">
                {filteredJobs.map((job) => (
                  <div
                    key={job.id}
                    className="group flex flex-col justify-between gap-4 rounded-2xl border border-black/[0.06] bg-white p-5 shadow-soft transition-all hover:border-black/[0.14] hover:shadow-card md:flex-row md:items-center"
                  >
                    <div className="space-y-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className={`tabular-nums rounded-full px-2.5 py-0.5 text-[12px] font-bold ${
                            job.score >= 75
                              ? "border border-emerald-200 bg-emerald-50 text-emerald-700"
                              : job.score >= 55
                              ? "border border-amber-200 bg-amber-50 text-amber-800"
                              : "bg-[#f5f5f7] text-[#6e6e73]"
                          }`}
                        >
                          {job.score}% match
                        </span>
                        <span className="rounded-full bg-[#f5f5f7] px-2.5 py-0.5 text-[11px] font-semibold text-[#6e6e73]">
                          {job.source}
                        </span>
                        {job.type_contrat && (
                          <span className="rounded-full bg-[#eef6ff] px-2.5 py-0.5 text-[11px] font-semibold text-[#0071e3]">
                            {job.type_contrat}
                          </span>
                        )}
                        {job.is_new && (
                          <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-bold text-indigo-700">
                            NEW
                          </span>
                        )}
                        {job.ghost_risk && job.ghost_risk.level !== "closed" && (
                          <span
                            className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                              job.ghost_risk.level === "fresh"
                                ? "bg-emerald-50 text-emerald-700"
                                : job.ghost_risk.level === "aging"
                                ? "bg-amber-50 text-amber-800"
                                : "bg-red-50 text-red-700"
                            }`}
                          >
                            {job.ghost_risk.level === "fresh"
                              ? lang === "fr"
                                ? "Fraîche"
                                : "Fresh"
                              : job.ghost_risk.level === "aging"
                              ? lang === "fr"
                                ? `Ancienne (${job.ghost_risk.age_days ?? 14}j+)`
                                : `Aging (${job.ghost_risk.age_days ?? 14}d+)`
                              : lang === "fr"
                              ? `Risque fantôme (${job.ghost_risk.age_days ?? 35}j+)`
                              : `Ghost risk (${job.ghost_risk.age_days ?? 35}d+)`}
                          </span>
                        )}
                      </div>
                      <h3 className="text-[16px] font-bold tracking-tight text-[#1d1d1f]">
                        {job.titre}
                      </h3>
                      <div className="text-[13px] text-[#6e6e73]">
                        <span className="font-medium text-[#1d1d1f]">
                          {job.entreprise || "Entreprise"}
                        </span>{" "}
                        · {job.localisation || "France"}
                        {job.date_publication ? ` · ${job.date_publication}` : ""}
                      </div>
                      {job.stack_detectee?.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 pt-0.5">
                          {job.stack_detectee.slice(0, 8).map((s: string) => (
                            <span
                              key={s}
                              className="rounded-lg border border-black/[0.05] bg-[#fbfbfd] px-2 py-0.5 text-[11px] font-medium text-[#6e6e73]"
                            >
                              {s}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleOpenTailor(job)}
                        className="inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-[#0071e3] to-indigo-600 px-4 py-2 text-[12px] font-semibold text-white shadow-sm transition-all hover:-translate-y-0.5 hover:shadow-md"
                      >
                        <Sparkles className="h-3.5 w-3.5" />
                        {t("tailorBtn")}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleTrackJob(job, "saved")}
                        className="rounded-full border border-black/[0.1] bg-white px-3.5 py-2 text-[12px] font-semibold text-[#1d1d1f] transition-colors hover:bg-[#f5f5f7]"
                      >
                        {t("saveBtn")}
                      </button>
                      {job.url && (
                        <a
                          href={job.url}
                          target="_blank"
                          rel="noreferrer"
                          aria-label={lang === "fr" ? `Ouvrir l'offre : ${job.titre}` : `Open job: ${job.titre}`}
                          className="inline-flex items-center gap-1 rounded-full border border-black/[0.1] bg-white px-3.5 py-2 text-[12px] font-semibold text-[#1d1d1f] transition-colors hover:bg-[#f5f5f7]"
                        >
                          {t("openOffer")}
                          <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      )}
                      <button
                        type="button"
                        disabled={deletingJobId === job.id}
                        onClick={() => handleDeleteJob(job)}
                        aria-label={lang === "fr" ? `Supprimer l'offre : ${job.titre}` : `Delete job: ${job.titre}`}
                        className="inline-flex items-center rounded-full border border-black/[0.08] bg-white p-2 text-[#86868b] transition-colors hover:border-red-200 hover:bg-red-50 hover:text-red-600 disabled:opacity-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {jobs.length < jobsTotal && (
              <div className="mt-4 text-center">
                <button
                  type="button"
                  disabled={loadingMoreJobs}
                  onClick={handleLoadMoreJobs}
                  className="rounded-full border border-black/[0.1] bg-white px-5 py-2 text-sm font-semibold text-[#1d1d1f] shadow-soft hover:bg-[#f5f5f7] disabled:opacity-60"
                >
                  {loadingMoreJobs
                    ? "..."
                    : lang === "fr"
                      ? `Afficher plus (${jobs.length}/${jobsTotal})`
                      : `Load more (${jobs.length}/${jobsTotal})`}
                </button>
              </div>
            )}
          </div>
        )}

        {/* TAB 2: APPLICATIONS TRACKER */}
        {tab === "applications" && (
          <div className="mt-6 overflow-x-auto rounded-3xl border border-black/[0.06] bg-white shadow-soft">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-black/[0.06] bg-[#fbfbfd] text-[11px] font-bold uppercase tracking-wider text-[#86868b]">
                <tr>
                  <th className="px-5 py-3.5">Poste</th>
                  <th className="px-5 py-3.5">Entreprise</th>
                  <th className="px-5 py-3.5">Canal</th>
                  <th className="px-5 py-3.5">Statut</th>
                  <th className="px-5 py-3.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-black/[0.05]">
                {apps.map((a) => (
                  <tr key={a.id} className="transition-colors hover:bg-[#fbfbfd]">
                    <td className="px-5 py-3.5 font-semibold text-[#1d1d1f]">
                      {a.url ? (
                        <a href={a.url} target="_blank" rel="noreferrer" className="hover:text-[#0071e3] hover:underline">
                          {a.titre}
                        </a>
                      ) : (
                        a.titre
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-[#6e6e73]">{a.entreprise}</td>
                    <td className="px-5 py-3.5">
                      <span className="rounded-full bg-[#f5f5f7] px-2.5 py-0.5 text-[11px] font-semibold text-[#1d1d1f]">
                        {a.channel}
                      </span>
                    </td>
                    <td className="px-5 py-3.5">
                      <select
                        value={a.status}
                        onChange={(e) => handleUpdateAppStatus(a.id, e.target.value)}
                        className="rounded-full border border-[#d2d2d7] bg-white px-3 py-1 text-xs font-semibold text-[#1d1d1f] focus:border-[#0071e3] focus:outline-none"
                      >
                        <option value="saved">Saved</option>
                        <option value="queued">Queued</option>
                        <option value="applied">Applied</option>
                        <option value="interview">Interview</option>
                        <option value="offer">Offer</option>
                        <option value="rejected">Rejected</option>
                      </select>
                    </td>
                    <td className="px-5 py-3.5">
                      <button
                        type="button"
                        onClick={() => handleDeleteApp(a.id)}
                        aria-label={lang === "fr" ? `Supprimer la candidature : ${a.titre}` : `Delete application: ${a.titre}`}
                        className="rounded-full p-1.5 text-[#86868b] transition-colors hover:bg-red-50 hover:text-red-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
                {apps.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-5 py-12 text-center text-[#6e6e73]">
                      {lang === "fr" ? "Aucune candidature suivie." : "No tracked applications yet."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
            {apps.length < appsTotal && (
              <div className="border-t border-black/[0.05] p-4 text-center">
                <button
                  type="button"
                  disabled={loadingMoreApps}
                  onClick={handleLoadMoreApps}
                  className="rounded-full border border-black/[0.1] bg-white px-5 py-2 text-sm font-semibold text-[#1d1d1f] shadow-soft hover:bg-[#f5f5f7] disabled:opacity-60"
                >
                  {loadingMoreApps
                    ? "..."
                    : lang === "fr"
                      ? `Afficher plus (${apps.length}/${appsTotal})`
                      : `Load more (${apps.length}/${appsTotal})`}
                </button>
              </div>
            )}
          </div>
        )}

        {/* TAB 3: PROFILE & CV */}
        {tab === "profile" && (
          <>
          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-base font-bold text-slate-900">CV & Context</h2>
              <div>
                <label className="block text-xs font-semibold text-slate-600">{t("uploadCv")}</label>
                <label className="mt-2 flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-slate-300 p-4 text-xs font-medium text-slate-600 hover:bg-slate-50">
                  <FileUp className="h-4 w-4" />
                  <span>{profile.cv_filename || "PDF (max 8 MB)"}</span>
                  <input
                    type="file"
                    accept=".pdf"
                    className="hidden"
                    onChange={(e) =>
                      e.target.files?.[0] && handleUploadFile("/api/profile/cv", e.target.files[0])
                    }
                  />
                </label>
                {profile.cv_stack?.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1">
                    {profile.cv_stack.map((kw: string) => (
                      <span key={kw} className="rounded bg-blue-50 px-2 py-0.5 text-xs text-blue-700">
                        {kw}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div className="border-t border-slate-100 pt-4">
                <label className="block text-xs font-semibold text-slate-600">
                  {t("importContext")}
                </label>
                <label className="mt-2 flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-slate-300 p-3 text-xs font-medium text-slate-600 hover:bg-slate-50">
                  <FileUp className="h-4 w-4" />
                  <span>context.json</span>
                  <input
                    type="file"
                    accept=".json"
                    className="hidden"
                    onChange={(e) =>
                      e.target.files?.[0] &&
                      handleUploadFile("/api/profile/import-context", e.target.files[0])
                    }
                  />
                </label>
              </div>
            </div>

            <form
              onSubmit={handleSaveProfile}
              className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2"
            >
              <h2 className="text-base font-bold text-slate-900">
                {lang === "fr" ? "Critères & Auto-remplissage ATS" : "Criteria & ATS Autofill Data"}
              </h2>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="text-xs font-medium text-slate-600">Nom complet</label>
                  <input
                    value={profile.full_name || ""}
                    onChange={(e) => setProfile({ ...profile, full_name: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Téléphone</label>
                  <input
                    value={profile.phone || ""}
                    onChange={(e) => setProfile({ ...profile, phone: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Localisation</label>
                  <input
                    value={profile.location || ""}
                    onChange={(e) => setProfile({ ...profile, location: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Niveau cible</label>
                  <select
                    value={profile.level || "alternant"}
                    onChange={(e) => setProfile({ ...profile, level: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="alternant">Alternant</option>
                    <option value="junior">Junior</option>
                    <option value="confirmé">Confirmé</option>
                    <option value="senior">Senior</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">École / Formation</label>
                  <input
                    value={profile.school || ""}
                    onChange={(e) => setProfile({ ...profile, school: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium text-slate-600">Rythme & Disponibilité</label>
                  <input
                    value={profile.study_rhythm || ""}
                    onChange={(e) => setProfile({ ...profile, study_rhythm: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="text-xs font-medium text-slate-600">
                  Postes cibles (séparés par virgule)
                </label>
                <input
                  value={targetRolesInput}
                  onChange={(e) => setTargetRolesInput(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-600">
                  Mots-clés positifs (séparés par virgule)
                </label>
                <input
                  value={keywordsInput}
                  onChange={(e) => setKeywordsInput(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-600">
                  Entreprises prioritaires (séparées par virgule)
                </label>
                <input
                  value={targetCompaniesInput}
                  onChange={(e) => setTargetCompaniesInput(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(profile.ignore_non_alternance)}
                  onChange={(e) =>
                    setProfile({ ...profile, ignore_non_alternance: e.target.checked })
                  }
                />
                {lang === "fr"
                  ? "Filtrer strictement les offres sans mention d'alternance"
                  : "Strictly filter out non-apprenticeship offers"}
              </label>

              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={Boolean(profile.daily_digest_enabled ?? true)}
                  onChange={(e) =>
                    setProfile({ ...profile, daily_digest_enabled: e.target.checked })
                  }
                />
                {lang === "fr"
                  ? "Veille quotidienne automatique + digest email des nouvelles offres"
                  : "Automatic daily discovery + email digest of new jobs"}
              </label>

              {/* Instant Signal Radar */}
              <div className="rounded-2xl border border-[#0071e3]/20 bg-[#eef6ff]/40 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Bell className="h-4 w-4 text-[#0071e3]" />
                    <span className="text-sm font-bold text-[#1d1d1f]">
                      {lang === "fr"
                        ? "Signal Radar (Alertes instantanées Premiers-20)"
                        : "Signal Radar (First-20 Instant Alerts)"}
                    </span>
                  </div>
                  <button
                    type="button"
                    disabled={testingAlert}
                    onClick={handleTestAlert}
                    className="rounded-full border border-[#0071e3]/30 bg-white px-3 py-1 text-xs font-semibold text-[#0071e3] transition-colors hover:bg-[#eef6ff] disabled:opacity-50"
                  >
                    {testingAlert ? "..." : lang === "fr" ? "Tester l'alerte" : "Test alert"}
                  </button>
                </div>

                <label className="mt-3 flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={Boolean(profile.instant_alerts_enabled ?? true)}
                    onChange={(e) =>
                      setProfile({ ...profile, instant_alerts_enabled: e.target.checked })
                    }
                  />
                  {lang === "fr"
                    ? "Notifier immédiatement dès qu'une offre dépasse le score cible"
                    : "Notify immediately when a new job exceeds target score"}
                </label>

                <div className="mt-3 grid gap-3 sm:grid-cols-3">
                  <div>
                    <label className="text-xs font-medium text-slate-600">
                      {lang === "fr" ? "Score min alerte (%)" : "Alert min score (%)"}
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={profile.alert_min_score ?? 80}
                      onChange={(e) =>
                        setProfile({ ...profile, alert_min_score: Number(e.target.value) })
                      }
                      className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="text-xs font-medium text-slate-600">
                      Webhook Discord / Slack (https://...)
                    </label>
                    <input
                      type="url"
                      placeholder="https://discord.com/api/webhooks/..."
                      value={profile.alert_webhook_url || ""}
                      onChange={(e) =>
                        setProfile({ ...profile, alert_webhook_url: e.target.value })
                      }
                      className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                  <div className="sm:col-span-3">
                    <label className="text-xs font-medium text-slate-600">
                      Telegram Chat ID ({lang === "fr" ? "optionnel" : "optional"})
                    </label>
                    <input
                      type="text"
                      placeholder="123456789"
                      value={profile.telegram_chat_id || ""}
                      onChange={(e) =>
                        setProfile({ ...profile, telegram_chat_id: e.target.value })
                      }
                      className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                  </div>
                </div>
              </div>

              <button
                type="submit"
                className="rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-brand-700"
              >
                {t("saveProfile")}
              </button>
            </form>
          </div>

          <div className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-base font-bold text-slate-900">
              {lang === "fr" ? "Sécurité du compte" : "Account security"}
            </h2>

            <div className="mt-5 grid gap-6 md:grid-cols-2">
              <div>
                <h3 className="text-sm font-semibold text-slate-800">
                  {lang === "fr" ? "Changer le mot de passe" : "Change password"}
                </h3>
                <div className="mt-2 space-y-2">
                  <input
                    type="password"
                    autoComplete="current-password"
                    aria-label={lang === "fr" ? "Mot de passe actuel" : "Current password"}
                    placeholder={lang === "fr" ? "Mot de passe actuel" : "Current password"}
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="password"
                    autoComplete="new-password"
                    aria-label={lang === "fr" ? "Nouveau mot de passe" : "New password"}
                    placeholder={lang === "fr" ? "Nouveau mot de passe (10+ car., 1 chiffre)" : "New password (10+ chars, 1 digit)"}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="button"
                    onClick={handleChangePassword}
                    disabled={!currentPassword || !newPassword}
                    className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
                  >
                    {lang === "fr" ? "Mettre à jour" : "Update password"}
                  </button>
                </div>
              </div>

              <div>
                <h3 className="text-sm font-semibold text-slate-800">
                  {lang === "fr" ? "Changer l'email" : "Change email"}
                </h3>
                <div className="mt-2 space-y-2">
                  <input
                    type="password"
                    autoComplete="current-password"
                    aria-label={lang === "fr" ? "Mot de passe" : "Password"}
                    placeholder={lang === "fr" ? "Mot de passe (confirmation)" : "Password (confirm)"}
                    value={emailPassword}
                    onChange={(e) => setEmailPassword(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="email"
                    autoComplete="email"
                    aria-label={lang === "fr" ? "Nouvelle adresse email" : "New email address"}
                    placeholder={lang === "fr" ? "Nouvelle adresse email" : "New email address"}
                    value={newEmail}
                    onChange={(e) => setNewEmail(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="button"
                    onClick={handleChangeEmail}
                    disabled={!emailPassword || !newEmail}
                    className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
                  >
                    {lang === "fr" ? "Mettre à jour" : "Update email"}
                  </button>
                </div>
              </div>
            </div>

            <div className="mt-6 border-t border-slate-100 pt-5">
              <h3 className="text-sm font-semibold text-slate-800">
                {lang === "fr" ? "Double authentification (TOTP)" : "Two-factor authentication (TOTP)"}
                <span className="ml-2 rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
                  {user.mfa_enabled
                    ? lang === "fr" ? "Activée" : "Enabled"
                    : lang === "fr" ? "Désactivée" : "Disabled"}
                </span>
              </h3>
              {!user.mfa_enabled && !mfaSetup && (
                <button
                  type="button"
                  onClick={handleMfaSetup}
                  className="mt-2 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                >
                  {lang === "fr" ? "Activer la 2FA" : "Enable 2FA"}
                </button>
              )}
              {mfaSetup && (
                <div className="mt-3 space-y-2 text-sm text-slate-700">
                  <p>
                    {lang === "fr"
                      ? "Ajoutez ce secret dans votre application d'authentification (ou scannez l'URL otpauth), puis confirmez avec un code :"
                      : "Add this secret to your authenticator app (or use the otpauth URL), then confirm with a code:"}
                  </p>
                  <code className="block overflow-x-auto rounded-lg bg-slate-100 px-3 py-2 text-xs">{mfaSetup.secret}</code>
                  <code className="block overflow-x-auto rounded-lg bg-slate-100 px-3 py-2 text-xs">{mfaSetup.otpauth_url}</code>
                  <p className="text-xs text-slate-500">
                    {lang === "fr" ? "Codes de secours (à conserver, usage unique) :" : "Backup codes (save them, one-time use):"}
                  </p>
                  <code className="block rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
                    {mfaSetup.backup_codes.join("  ·  ")}
                  </code>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      aria-label={lang === "fr" ? "Code de confirmation" : "Confirmation code"}
                      placeholder="123456"
                      value={mfaConfirmCode}
                      onChange={(e) => setMfaConfirmCode(e.target.value)}
                      className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                    />
                    <button
                      type="button"
                      onClick={handleMfaConfirm}
                      disabled={!mfaConfirmCode}
                      className="rounded-xl bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                    >
                      {lang === "fr" ? "Confirmer" : "Confirm"}
                    </button>
                  </div>
                </div>
              )}
              {user.mfa_enabled && (
                <div className="mt-3 flex flex-wrap gap-2">
                  <input
                    type="password"
                    autoComplete="current-password"
                    aria-label={lang === "fr" ? "Mot de passe (désactivation 2FA)" : "Password (disable 2FA)"}
                    placeholder={lang === "fr" ? "Mot de passe" : "Password"}
                    value={mfaDisablePassword}
                    onChange={(e) => setMfaDisablePassword(e.target.value)}
                    className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="text"
                    aria-label={lang === "fr" ? "Code 2FA (désactivation)" : "2FA code (disable)"}
                    placeholder={lang === "fr" ? "Code 2FA ou secours" : "2FA or backup code"}
                    value={mfaDisableCode}
                    onChange={(e) => setMfaDisableCode(e.target.value)}
                    className="rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="button"
                    onClick={handleMfaDisable}
                    disabled={!mfaDisablePassword || !mfaDisableCode}
                    className="rounded-xl border border-red-200 bg-red-50 px-4 py-2 text-sm font-semibold text-red-700 hover:bg-red-100 disabled:opacity-50"
                  >
                    {lang === "fr" ? "Désactiver la 2FA" : "Disable 2FA"}
                  </button>
                </div>
              )}
            </div>

            <div className="mt-6 border-t border-slate-100 pt-5">
              <h3 className="text-sm font-semibold text-slate-800">
                {lang === "fr" ? "Sessions actives" : "Active sessions"}
              </h3>
              {sessions.length === 0 ? (
                <p className="mt-2 text-sm text-slate-500">
                  {lang === "fr" ? "Aucune session enregistrée." : "No recorded sessions."}
                </p>
              ) : (
                <ul className="mt-2 divide-y divide-slate-100 text-sm">
                  {sessions.map((s) => (
                    <li key={s.jti} className="flex flex-wrap items-center justify-between gap-2 py-2">
                      <span className="text-slate-700">
                        {s.current && (
                          <span className="mr-2 rounded bg-emerald-100 px-1.5 py-0.5 text-xs font-semibold text-emerald-700">
                            {lang === "fr" ? "Cet appareil" : "This device"}
                          </span>
                        )}
                        <span className="break-all">{s.user_agent || "—"}</span>
                        <span className="text-slate-400"> · {s.ip || "—"}</span>
                      </span>
                      {!s.current && (
                        <button
                          type="button"
                          onClick={() => handleRevokeSession(s.jti)}
                          aria-label={lang === "fr" ? "Révoquer cette session" : "Revoke this session"}
                          className="rounded-lg border border-red-200 px-2.5 py-1 text-xs font-semibold text-red-600 hover:bg-red-50"
                        >
                          {lang === "fr" ? "Révoquer" : "Revoke"}
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
          </>
        )}

        {/* TAB 4: BILLING & CHROME EXTENSION */}
        {tab === "billing" && (
          <>
          <div className="mt-6 grid gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-bold text-slate-900">
                {lang === "fr" ? "Votre abonnement" : "Your Subscription"}
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                {user.is_owner
                  ? t("ownerBadge")
                  : `${t("currentPlan")}: ${user.plan.toUpperCase()}`}
              </p>

              {!user.is_owner && (
                <div className="mt-5 flex flex-wrap gap-3">
                  <button
                    type="button"
                    onClick={() => handleCheckout("pro")}
                    className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
                  >
                    <Rocket className="h-4 w-4" />
                    Pro (19€/mo)
                  </button>
                  <button
                    type="button"
                    onClick={() => handleCheckout("turbo")}
                    className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                  >
                    <Sparkles className="h-4 w-4" />
                    Turbo (39€/mo)
                  </button>
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-bold text-slate-900">{t("extKeyLabel")}</h2>
              <p className="mt-1 text-xs text-slate-500">
                {lang === "fr"
                  ? "Collez cette clé dans l'extension Chrome (`extension/`) pour pré-remplir Lever, Greenhouse, Ashby, WTTJ et LinkedIn."
                  : "Paste this key into the Chrome Extension (`extension/`) to autofill Lever, Greenhouse, Ashby, WTTJ, and LinkedIn."}
              </p>
              <div className="mt-4 flex items-center gap-2">
                <code className="flex-1 overflow-x-auto rounded-xl bg-slate-100 px-3 py-2 text-xs text-slate-800">
                  {freshExtKey || user.extension_api_key_hint || user.extension_api_key || "••••••••"}
                </code>
                <button
                  type="button"
                  disabled={!freshExtKey}
                  aria-label={lang === "fr" ? "Copier la clé API" : "Copy API key"}
                  onClick={() => {
                    navigator.clipboard.writeText(freshExtKey);
                    showNotice("API Key copied!");
                  }}
                  className="rounded-xl border border-slate-300 p-2 hover:bg-slate-50 disabled:opacity-40"
                >
                  <Copy className="h-4 w-4" />
                </button>
              </div>
              {!freshExtKey && (
                <p className="mt-2 text-xs text-slate-500">
                  {lang === "fr"
                    ? "Pour des raisons de sécurité, la clé n'est affichée qu'une seule fois, juste après régénération. Régénérez-la pour l'obtenir."
                    : "For security, the key is shown only once, right after rotation. Regenerate it to get a copy."}
                </p>
              )}
              <button
                type="button"
                onClick={handleRotateKey}
                className="mt-3 text-xs font-semibold text-brand-600 hover:underline"
              >
                {t("rotateKey")}
              </button>
            </div>
          </div>

          <div className="mt-6 rounded-2xl border border-red-200 bg-white p-6 shadow-sm">
            <h2 className="text-lg font-bold text-red-700">
              {lang === "fr" ? "Zone sensible" : "Danger zone"}
            </h2>
            <p className="mt-1 text-sm text-slate-600">
              {lang === "fr"
                ? "Supprimez définitivement votre compte, votre CV et toutes vos données."
                : "Permanently delete your account, your CV and all your data."}
            </p>
            {!showDeleteConfirm ? (
              <button
                type="button"
                onClick={() => setShowDeleteConfirm(true)}
                className="mt-4 inline-flex items-center gap-2 rounded-xl bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700"
              >
                <Trash2 className="h-4 w-4" />
                {lang === "fr" ? "Supprimer mon compte" : "Delete my account"}
              </button>
            ) : (
              <div className="mt-4 space-y-2">
                <p className="text-sm text-red-700">
                  {lang === "fr"
                    ? "Cette action est irréversible. Confirmez avec votre mot de passe :"
                    : "This cannot be undone. Confirm with your password:"}
                </p>
                <div className="flex flex-wrap gap-2">
                  <input
                    type="password"
                    autoComplete="current-password"
                    aria-label={lang === "fr" ? "Mot de passe de confirmation" : "Confirmation password"}
                    placeholder={lang === "fr" ? "Votre mot de passe" : "Your password"}
                    value={deletePassword}
                    onChange={(e) => setDeletePassword(e.target.value)}
                    className="rounded-xl border border-red-300 px-3 py-2 text-sm"
                  />
                  <button
                    type="button"
                    onClick={handleDeleteAccount}
                    disabled={!deletePassword}
                    className="rounded-xl bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                  >
                    {lang === "fr" ? "Confirmer la suppression" : "Confirm deletion"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setShowDeleteConfirm(false);
                      setDeletePassword("");
                    }}
                    className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-600 hover:bg-slate-50"
                  >
                    {lang === "fr" ? "Annuler" : "Cancel"}
                  </button>
                </div>
              </div>
            )}
          </div>
          </>
        )}

        {/* TAB 5: OWNER ADMIN */}
        {tab === "admin" && user.is_owner && adminData && (
          <div className="mt-6 space-y-5">
            <div className="grid gap-4 sm:grid-cols-4">
              <div className="rounded-2xl border border-slate-200 bg-white p-4">
                <div className="text-xs text-slate-500">Total Users</div>
                <div className="text-2xl font-bold">{adminData.total_users}</div>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-4">
                <div className="text-xs text-slate-500">Estimated MRR</div>
                <div className="text-2xl font-bold">{adminData.estimated_mrr_eur}€</div>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-4">
                <div className="text-xs text-slate-500">Jobs Tracked</div>
                <div className="text-2xl font-bold">{adminData.total_jobs_tracked}</div>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-white p-4">
                <div className="text-xs text-slate-500">Applications Logged</div>
                <div className="text-2xl font-bold">{adminData.total_applications}</div>
              </div>
            </div>

            {analytics && (
              <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                <div className="text-sm font-bold text-slate-900">Analytics (30 j)</div>
                <div className="mt-2 grid gap-3 text-sm text-slate-600 sm:grid-cols-3">
                  <div>
                    {lang === "fr" ? "Inscriptions (7 j / 30 j)" : "Signups (7d / 30d)"}:{" "}
                    <strong className="text-slate-900">
                      {analytics.signups.last_7d} / {analytics.signups.last_30d}
                    </strong>
                  </div>
                  <div>
                    {lang === "fr" ? "Emails vérifiés · 2FA" : "Verified emails · MFA"}:{" "}
                    <strong className="text-slate-900">
                      {analytics.email_verified_users} · {analytics.mfa_users}
                    </strong>
                  </div>
                  <div>
                    Scrapes / Tailor / Apps:{" "}
                    <strong className="text-slate-900">
                      {analytics.activation_30d.scrape_started} / {analytics.activation_30d.tailor_generated} /{" "}
                      {analytics.activation_30d.application_created}
                    </strong>
                  </div>
                </div>
              </div>
            )}

            <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">User</th>
                    <th className="px-4 py-3">Plan</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Set Plan</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {adminData.users.map((u) => (
                    <tr key={u.id}>
                      <td className="px-4 py-3">
                        <div className="font-semibold">{u.full_name || "—"}</div>
                        <div className="text-xs text-slate-500">{u.email}</div>
                      </td>
                      <td className="px-4 py-3 font-semibold">{u.plan}</td>
                      <td className="px-4 py-3 text-xs">{u.subscription_status}</td>
                      <td className="px-4 py-3">
                        <select
                          value={u.plan}
                          onChange={async (e) => {
                            await apiFetch(`/api/admin/users/${u.id}/plan`, {
                              method: "PATCH",
                              body: JSON.stringify({ plan: e.target.value }),
                            });
                            await loadAll();
                          }}
                          className="rounded-lg border border-slate-300 px-2 py-1 text-xs"
                        >
                          <option value="free">free</option>
                          <option value="pro">pro</option>
                          <option value="turbo">turbo</option>
                          <option value="owner">owner</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* AI Tailor & Email Apply Modal */}
      {selectedJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#1d1d1f]/45 p-4 backdrop-blur-sm">
          <div className="animate-fade-up max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-3xl border border-black/[0.08] bg-white p-6 shadow-window sm:p-7">
            <div className="flex items-start justify-between gap-4 border-b border-black/[0.06] pb-4">
              <div>
                <span className="inline-flex items-center gap-1 rounded-full bg-[#eef6ff] px-2.5 py-0.5 text-[11px] font-bold text-[#0071e3]">
                  <Sparkles className="h-3 w-3" />
                  AI Tailor & Apply
                </span>
                <h3 className="mt-2 text-lg font-bold tracking-tight text-[#1d1d1f]">
                  {selectedJob.titre}
                </h3>
                <p className="text-[13px] font-medium text-[#6e6e73]">{selectedJob.entreprise}</p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedJob(null)}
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
                  onClick={handleRunTailor}
                  className="inline-flex items-center gap-2 rounded-full bg-[#0071e3] px-5 py-2 text-sm font-medium text-white hover:bg-[#0077ed] disabled:opacity-60"
                >
                  <Sparkles className="h-4 w-4" />
                  {tailoring ? "..." : t("tailorBtn")}
                </button>
                <button
                  type="button"
                  disabled={downloadingCv}
                  onClick={handleDownloadTailoredCv}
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
                  <label className="block text-xs font-semibold text-[#6e6e73]">
                    Lettre / Message
                  </label>
                  <textarea
                    rows={7}
                    value={tailorResult.cover_letter}
                    onChange={(e) =>
                      setTailorResult({ ...tailorResult, cover_letter: e.target.value })
                    }
                    className="mt-1 w-full rounded-xl border border-[#d2d2d7] p-3 text-sm text-[#1d1d1f] focus:border-[#0071e3] focus:outline-none"
                  />
                </div>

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
                  onClick={handleEmailApply}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  <Mail className="h-4 w-4" />
                  {emailSending ? "..." : t("emailApplyBtn")}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
