"use client";

import { Copy, Rocket, Sparkles, Trash2 } from "lucide-react";
import type { useLang } from "@/lib/i18n";
import type { AuthUser } from "@/lib/types";

interface BillingTabProps {
  lang: "fr" | "en";
  t: ReturnType<typeof useLang>["t"];
  user: AuthUser;
  billingCycle: "monthly" | "annual";
  onChangeBillingCycle: (cycle: "monthly" | "annual") => void;
  onCheckout: (plan: "pro" | "turbo", cycle: "monthly" | "annual") => void;
  freshExtKey: string;
  onRotateKey: () => void;
  onShowNotice: (msg: string) => void;
  showDeleteConfirm: boolean;
  setShowDeleteConfirm: (show: boolean) => void;
  deletePassword: string;
  setDeletePassword: (val: string) => void;
  onDeleteAccount: () => void;
}

export function BillingTab({
  lang,
  t,
  user,
  billingCycle,
  onChangeBillingCycle,
  onCheckout,
  freshExtKey,
  onRotateKey,
  onShowNotice,
  showDeleteConfirm,
  setShowDeleteConfirm,
  deletePassword,
  setDeletePassword,
  onDeleteAccount,
}: BillingTabProps) {
  const isAnnual = billingCycle === "annual";
  const proLabel = isAnnual ? "Pro (15€/mo · 180€/yr)" : "Pro (19€/mo)";
  const turboLabel = isAnnual ? "Turbo (31€/mo · 372€/yr)" : "Turbo (39€/mo)";

  return (
    <>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-bold text-slate-900">
            {lang === "fr" ? "Votre abonnement" : "Your Subscription"}
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            {user.is_owner ? t("ownerBadge") : `${t("currentPlan")}: ${user.plan.toUpperCase()}`}
          </p>

          {!user.is_owner && (
            <>
              <div className="mt-4 inline-flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 p-1">
                <button
                  type="button"
                  onClick={() => onChangeBillingCycle("monthly")}
                  className={`rounded-full px-3 py-1 text-xs font-semibold transition-all ${
                    !isAnnual ? "bg-slate-900 text-white shadow-sm" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {lang === "fr" ? "Mensuel" : "Monthly"}
                </button>
                <button
                  type="button"
                  onClick={() => onChangeBillingCycle("annual")}
                  className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-semibold transition-all ${
                    isAnnual ? "bg-slate-900 text-white shadow-sm" : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {lang === "fr" ? "Annuel" : "Annual"}
                  <span className="rounded-full bg-emerald-500/20 px-1.5 py-0.5 text-[10px] font-bold text-emerald-700">
                    -20%
                  </span>
                </button>
              </div>

              <div className="mt-5 flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => onCheckout("pro", billingCycle)}
                  className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
                >
                  <Rocket className="h-4 w-4" />
                  {proLabel}
                </button>
                <button
                  type="button"
                  onClick={() => onCheckout("turbo", billingCycle)}
                  className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                >
                  <Sparkles className="h-4 w-4" />
                  {turboLabel}
                </button>
              </div>
            </>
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
                onShowNotice("API Key copied!");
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
            onClick={onRotateKey}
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
                onClick={onDeleteAccount}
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
  );
}
