"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import type { MatchItem } from "@/lib/types";
import { useProfileContext } from "@/components/ProfileContext";
import { ContactStatusBadge } from "@/components/Badges";

export default function FoundersIndexPage() {
  const { activeProfileId } = useProfileContext();
  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!activeProfileId) {
      setLoading(false);
      return;
    }
    api
      .getMatches(activeProfileId, { limit: 25 })
      .then((res) => setMatches(res.matches))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [activeProfileId]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Founder Details
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Select a founder below (or from Discover Founders) to inspect full biography, company context, match score breakdown, contact verification checks, and source provenance links.
        </p>
      </div>

      {!activeProfileId ? (
        <div className="card p-6 text-sm text-slate-600">
          <p>
            Upload or create a profile first so founder dossiers include personalized match explanations.
          </p>
          <Link href="/profile" className="btn-primary mt-4">
            Go to My Profile <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      ) : loading ? (
        <div className="card p-6 text-sm text-slate-500">Loading founders...</div>
      ) : (
        <div className="card divide-y divide-slate-200">
          {matches.map((m) => (
            <Link
              key={m.founder.id}
              href={`/founders/${m.founder.id}`}
              className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 hover:bg-slate-50"
            >
              <div>
                <div className="text-sm font-semibold text-slate-900">
                  {m.founder.full_name}{" "}
                  <span className="font-normal text-slate-500">
                    · {m.founder.current_role || "Founder"} at {m.company.name}
                  </span>
                </div>
                <div className="text-xs text-slate-500">
                  {m.company.industry || "Startup"} · {m.company.headquarters || "Unknown location"}
                </div>
              </div>
              <div className="flex items-center gap-2.5">
                <ContactStatusBadge status={m.contact_summary.best_verification_status} />
                <span className="font-mono text-xs font-semibold text-slate-800">
                  {m.overall_score.toFixed(1)}
                </span>
                <ArrowRight className="h-4 w-4 text-slate-400" />
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
