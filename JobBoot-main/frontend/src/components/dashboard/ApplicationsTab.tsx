"use client";

import { Trash2 } from "lucide-react";
import type { ApplicationRecord } from "@/lib/types";

interface ApplicationsTabProps {
  lang: "fr" | "en";
  apps: ApplicationRecord[];
  appsTotal: number;
  loadingMoreApps: boolean;
  onUpdateStatus: (appId: number, status: string) => void;
  onDelete: (appId: number) => void;
  onLoadMore: () => void;
}

export function ApplicationsTab({
  lang,
  apps,
  appsTotal,
  loadingMoreApps,
  onUpdateStatus,
  onDelete,
  onLoadMore,
}: ApplicationsTabProps) {
  return (
    <div className="mt-6 overflow-x-auto rounded-3xl border border-black/[0.06] bg-white shadow-soft">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-black/[0.06] bg-[#fbfbfd] text-[11px] font-bold uppercase tracking-wider text-[#86868b]">
          <tr>
            <th className="px-5 py-3.5">{lang === "fr" ? "Poste" : "Role"}</th>
            <th className="px-5 py-3.5">{lang === "fr" ? "Entreprise" : "Company"}</th>
            <th className="px-5 py-3.5">{lang === "fr" ? "Canal" : "Channel"}</th>
            <th className="px-5 py-3.5">{lang === "fr" ? "Statut" : "Status"}</th>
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
                  onChange={(e) => onUpdateStatus(a.id, e.target.value)}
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
                  onClick={() => onDelete(a.id)}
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
            onClick={onLoadMore}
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
  );
}
