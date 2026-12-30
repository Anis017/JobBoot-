"use client";

import { apiFetch } from "@/lib/api";
import type { AdminAnalytics, AdminOverview } from "@/lib/types";

interface AdminTabProps {
  lang: "fr" | "en";
  adminData: AdminOverview;
  analytics: AdminAnalytics | null;
  onRefresh: () => Promise<void>;
}

export function AdminTab({ lang, adminData, analytics, onRefresh }: AdminTabProps) {
  return (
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
                      await onRefresh();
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
  );
}
