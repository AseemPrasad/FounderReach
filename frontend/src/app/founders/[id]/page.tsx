"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ExternalLink,
  Mail,
} from "lucide-react";
import { api } from "@/lib/api";
import type { FounderStandaloneResponse, MatchItem } from "@/lib/types";
import { useProfileContext } from "@/components/ProfileContext";
import { ContactStatusBadge, IndiaClassBadge } from "@/components/Badges";

function friendlySourceLabel(sourceType: string): string {
  const map: Record<string, string> = {
    yc_company_page: "Y Combinator Profile",
    yc_oss_api: "Y Combinator Directory",
    official_website: "Official Company Website",
    wikipedia_api: "Wikipedia",
    wikipedia_company_infobox: "Wikipedia Company Record",
    wikipedia_person_summary: "Wikipedia Biography",
  };
  return map[sourceType] ?? sourceType.replace(/_/g, " ");
}

export default function FounderDetailPage() {
  const params = useParams<{ id: string }>();
  const founderId = Number(params.id);
  const { activeProfileId } = useProfileContext();

  const [matchDetail, setMatchDetail] = useState<{
    rank: number;
    total_ranked: number;
    match: MatchItem;
  } | null>(null);
  const [standalone, setStandalone] = useState<FounderStandaloneResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!founderId || Number.isNaN(founderId)) return;
    setLoading(true);
    setError(null);

    const load = async () => {
      try {
        const base = await api.getFounderStandalone(founderId);
        setStandalone(base);
        if (activeProfileId) {
          const matched = await api.getFounderMatchDetail(activeProfileId, founderId);
          setMatchDetail(matched);
        } else {
          setMatchDetail(null);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load founder profile.");
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, [founderId, activeProfileId]);

  if (loading) {
    return <div className="card p-6 text-sm text-slate-500">Loading founder profile...</div>;
  }
  if (error || !standalone) {
    return (
      <div className="card border-rose-200 bg-rose-50 p-5 text-sm text-rose-800">
        {error || "Founder not found."}
      </div>
    );
  }

  const founder = standalone.founder;
  const company = standalone.company;
  const contacts = standalone.contacts;
  const match = matchDetail?.match ?? null;

  // Deduplicate source links cleanly by URL
  const uniqueSources = standalone.sources.filter(
    (s, idx, arr) => arr.findIndex((x) => x.source_url === s.source_url) === idx
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/discover"
          className="inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" /> Back to Discover
        </Link>
        <Link href={`/studio?founderId=${founder.id}`} className="btn-primary">
          <Mail className="h-4 w-4" /> Write Email
        </Link>
      </div>

      {/* Founder & Company Overview */}
      <section className="card p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              {founder.full_name}
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              {founder.current_role || "Founder"} at{" "}
              <span className="font-semibold text-slate-900">
                {company?.name || "Startup"}
              </span>
            </p>
            <div className="mt-2.5 flex flex-wrap items-center gap-2">
              {company && <IndiaClassBadge classification={company.india_classification} />}
              {company?.batch && (
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                  YC {company.batch}
                </span>
              )}
              {founder.linkedin_url && (
                <a
                  href={founder.linkedin_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
                >
                  LinkedIn <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          </div>

          {match && matchDetail && (
            <div
              title={match.score_scale_note}
              className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5 text-right"
            >
              <div className="font-mono text-2xl font-semibold text-slate-900">
                {match.overall_score.toFixed(1)}
              </div>
              <div className="text-xs text-slate-500">
                Rank #{matchDetail.rank} of {matchDetail.total_ranked}
              </div>
            </div>
          )}
        </div>

        <div className="mt-6 grid grid-cols-1 gap-6 border-t border-slate-100 pt-5 md:grid-cols-2">
          <div className="space-y-4">
            <div>
              <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                About {founder.full_name.split(" ")[0]}
              </h2>
              <p className="mt-1.5 text-sm leading-relaxed text-slate-800">
                {founder.biography || (
                  <span className="italic text-slate-400">
                    No public biography listed.
                  </span>
                )}
              </p>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="rounded-md bg-slate-50 p-3">
                <div className="text-[11px] font-medium text-slate-500">Education</div>
                <div className="mt-1 text-xs text-slate-800">
                  {founder.education || <span className="text-slate-400">—</span>}
                </div>
              </div>
              <div className="rounded-md bg-slate-50 p-3">
                <div className="text-[11px] font-medium text-slate-500">Past Companies</div>
                <div className="mt-1 text-xs text-slate-800">
                  {founder.previous_employers || <span className="text-slate-400">—</span>}
                </div>
              </div>
              <div className="rounded-md bg-slate-50 p-3">
                <div className="text-[11px] font-medium text-slate-500">Skills</div>
                <div className="mt-1 text-xs text-slate-800">
                  {founder.skills || <span className="text-slate-400">—</span>}
                </div>
              </div>
            </div>
          </div>

          <div className="space-y-3 rounded-md border border-slate-200 bg-slate-50 p-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                About {company?.name}
              </h2>
              {company?.website && (
                <a
                  href={company.website}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
                >
                  {company.domain || "Website"} <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
            <p className="text-sm leading-relaxed text-slate-800">
              {company?.description || "No company overview listed."}
            </p>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
              <span>
                <strong className="font-medium text-slate-800">Sector:</strong>{" "}
                {company?.industry || "—"}
              </span>
              <span>
                <strong className="font-medium text-slate-800">Location:</strong>{" "}
                {company?.headquarters || "—"}
              </span>
            </div>
          </div>
        </div>
      </section>

      {/* Why You Match */}
      {match && (
        <section className="card p-6">
          <h2 className="text-base font-semibold text-slate-900">Why You Match</h2>

          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-5">
            {Object.entries(match.component_scores).map(([dim, comp]) => {
              const labelMap: Record<string, string> = {
                skills_overlap: "Skills",
                education_and_experience: "Education & Past Cos",
                industry_relevance: "Sector",
                background_and_project_relevance: "Projects & Bio",
                geographic_relevance: "Location",
              };
              const pctVal =
                comp.status === "MISSING_DATA"
                  ? 40
                  : Math.round((comp.raw_score ?? 0) * 100);
              return (
                <div key={dim} className="rounded-md border border-slate-200 p-3">
                  <div className="text-xs font-medium text-slate-600">
                    {labelMap[dim] ?? dim}
                  </div>
                  <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className={`h-full rounded-full ${
                        comp.status === "MISSING_DATA" ? "bg-slate-300" : "bg-slate-900"
                      }`}
                      style={{ width: `${pctVal}%` }}
                    />
                  </div>
                  <div className="mt-1.5 text-[11px] text-slate-500">
                    {comp.status === "MISSING_DATA"
                      ? "Not publicly listed (neutral)"
                      : `${pctVal}% fit`}
                  </div>
                </div>
              );
            })}
          </div>

          <div className="mt-5 grid grid-cols-1 gap-5 md:grid-cols-2">
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Shared Background
              </h3>
              {match.positive_commonalities.length > 0 ? (
                <div className="mt-2 space-y-2">
                  {match.positive_commonalities.map((c, idx) => (
                    <div
                      key={idx}
                      className="rounded-md border border-emerald-200 bg-emerald-50/40 p-3 text-xs"
                    >
                      <div className="font-semibold text-slate-900">{c.summary}</div>
                      <div className="mt-1 text-slate-600">
                        {c.user_evidence} · {c.founder_evidence}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-xs text-slate-500">
                  No direct shared overlaps found between your profile and this founder.
                </p>
              )}
            </div>

            {match.missing_information.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Missing Public Data
                </h3>
                <ul className="mt-2 space-y-1.5 text-xs text-slate-600">
                  {match.missing_information.map((m, i) => (
                    <li key={i} className="rounded bg-slate-50 px-3 py-2">
                      {m}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </section>
      )}

      {/* Email & Verification Evidence */}
      <section className="card p-6">
        <h2 className="text-base font-semibold text-slate-900">
          Contact Information & Verification
        </h2>

        {contacts.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">
            No contact address available for this founder.
          </p>
        ) : (
          <div className="mt-4 space-y-3">
            {contacts.map((c, idx) => (
              <div
                key={c.id ?? idx}
                className={`rounded-md border p-4 ${
                  c.is_explicitly_published
                    ? "border-emerald-200 bg-emerald-50/30"
                    : "border-slate-200 bg-white"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-slate-900">
                      {c.email}
                    </span>
                    <ContactStatusBadge status={c.verification_status} />
                    <span className="text-xs text-slate-500">
                      via {c.discovery_source_label}
                    </span>
                  </div>
                  {c.source_url && (
                    <a
                      href={c.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
                    >
                      View source <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>

                <div className="mt-3 grid grid-cols-1 gap-4 text-xs md:grid-cols-2">
                  <div>
                    <div className="font-medium text-slate-700">Verified checks</div>
                    <ul className="mt-1 space-y-1 text-slate-600">
                      {c.checked_items.map((item, i) => (
                        <li key={i} className="flex items-start gap-1.5">
                          <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  <div>
                    <div className="font-medium text-slate-700">Not verified</div>
                    <ul className="mt-1 space-y-1 text-slate-600">
                      {c.unverified_items.map((item, i) => (
                        <li key={i} className="flex items-start gap-1.5">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Clean Source Links */}
      {uniqueSources.length > 0 && (
        <section className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Public Sources</h2>
          <div className="mt-3 flex flex-wrap gap-2">
            {uniqueSources.map((src, i) => (
              <a
                key={i}
                href={src.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:border-slate-400 hover:text-slate-950"
              >
                <span>{friendlySourceLabel(src.source_type)}</span>
                <ExternalLink className="h-3 w-3 text-slate-400" />
              </a>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
