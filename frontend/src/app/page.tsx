"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, AlertCircle, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import type { OverviewResponse } from "@/lib/types";
import { useProfileContext } from "@/components/ProfileContext";
import { ContactStatusBadge } from "@/components/Badges";

export default function OverviewPage() {
  const { activeProfileId } = useProfileContext();
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getOverview(activeProfileId);
      setData(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not connect to the backend."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProfileId]);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-44 animate-pulse rounded bg-slate-200" />
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="card h-24 animate-pulse bg-slate-100" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="card border-rose-200 bg-rose-50 p-6">
        <div className="flex items-start gap-3">
          <AlertCircle className="mt-0.5 h-5 w-5 text-rose-700" />
          <div>
            <h2 className="text-sm font-semibold text-rose-900">Backend offline</h2>
            <p className="mt-1 text-sm text-rose-800">{error}</p>
            <button onClick={() => void load()} className="btn-secondary mt-3">
              <RefreshCw className="h-4 w-4" /> Retry
            </button>
          </div>
        </div>
      </div>
    );
  }

  const m = data.metrics;
  const pc = data.profile_completion;

  const primaryCards = [
    {
      label: "Indian Startups",
      value: m.companies_total,
      sub: `${m.founders_identified} founders profiled`,
      href: "/data",
    },
    {
      label: "Your Profile",
      value: pc.has_profile ? `${pc.completion_percent}%` : "Not set",
      sub: pc.has_profile
        ? `${pc.full_name} · ${pc.review_status === "REVIEWED" ? "Reviewed" : "Needs review"}`
        : "Upload a resume to begin",
      href: "/profile",
    },
    {
      label: "Ranked Matches",
      value: m.matches_generated,
      sub: pc.has_profile ? "Scored against your profile" : "Waiting on your profile",
      href: "/discover",
    },
    {
      label: "Outreach",
      value: m.outreach_records_total,
      sub: `${m.drafts_created} drafts · ${m.test_emails_sent} test sent`,
      href: "/tracker",
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Overview
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Discover relevant Indian startup founders and write grounded, personal outreach.
          </p>
        </div>
        <Link
          href={pc.has_profile ? "/discover" : "/profile"}
          className="btn-primary"
        >
          {pc.has_profile ? "Discover Founders" : "Upload Resume"}
          <ArrowRight className="h-4 w-4" />
        </Link>
      </div>

      {/* 4 Clean Primary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {primaryCards.map((card) => (
          <Link
            key={card.label}
            href={card.href}
            className="card block p-4 transition-colors hover:border-slate-400"
          >
            <div className="text-xs font-medium text-slate-500">{card.label}</div>
            <div className="mt-1.5 text-2xl font-semibold tracking-tight text-slate-900">
              {card.value}
            </div>
            <div className="mt-1 text-xs text-slate-500">{card.sub}</div>
          </Link>
        ))}
      </div>

      {/* Top Matches & Guided Steps */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <section className="card p-5 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">
              Top Founder Matches
            </h2>
            <Link
              href="/discover"
              className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-950"
            >
              See all <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          {!pc.has_profile ? (
            <div className="mt-4 rounded-md border border-dashed border-slate-300 bg-slate-50 p-8 text-center">
              <p className="text-sm font-medium text-slate-900">
                Add your background to see your top matches
              </p>
              <p className="mt-1 text-xs text-slate-600">
                Upload your resume or enter a short profile to rank {m.founders_identified} founders by what you have in common.
              </p>
              <Link href="/profile" className="btn-primary mt-4">
                Add Your Background <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          ) : data.top_matches_preview.length === 0 ? (
            <p className="mt-4 text-sm text-slate-500">No founders available yet.</p>
          ) : (
            <div className="mt-3 divide-y divide-slate-100">
              {data.top_matches_preview.map((row) => (
                <div
                  key={row.founder_id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <Link
                        href={`/founders/${row.founder_id}`}
                        className="text-sm font-semibold text-slate-900 hover:underline"
                      >
                        {row.founder_name}
                      </Link>
                      <span className="text-xs text-slate-500">
                        {row.founder_role || "Founder"} · {row.company_name}
                      </span>
                    </div>
                    <div className="mt-0.5 text-xs text-slate-500">
                      {row.headquarters || "India"} · {row.commonalities_count} shared{" "}
                      {row.commonalities_count === 1 ? "signal" : "signals"}
                    </div>
                  </div>
                  <div className="flex items-center gap-2.5">
                    <ContactStatusBadge status={row.contact_status} />
                    <span className="w-11 text-right font-mono text-xs font-semibold text-slate-800">
                      {row.overall_score.toFixed(1)}
                    </span>
                    <Link
                      href={`/studio?founderId=${row.founder_id}`}
                      className="btn-secondary px-2.5 py-1 text-xs"
                    >
                      Write Email
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="card space-y-4 p-5">
          <h2 className="text-base font-semibold text-slate-900">Your Workflow</h2>
          <ol className="space-y-3 text-sm">
            {[
              {
                done: pc.has_profile && pc.review_status === "REVIEWED",
                href: "/profile",
                title: "Add & review background",
                desc: pc.has_profile ? pc.full_name : "Upload resume or paste profile",
              },
              {
                done: m.matches_generated > 0,
                href: "/discover",
                title: "Find matching founders",
                desc: "Filter by city, sector, or published email",
              },
              {
                done: m.drafts_created > 0,
                href: "/studio",
                title: "Draft & edit cold email",
                desc: "Grounded in shared background",
              },
              {
                done: m.test_emails_sent > 0,
                href: "/tracker",
                title: "Test-send & track",
                desc: data.system.outreach_sending.safe_test_recipient_email
                  ? `Test inbox: ${data.system.outreach_sending.safe_test_recipient_email}`
                  : "Preview-only mode",
              },
            ].map((step) => (
              <li key={step.title} className="flex items-start gap-2.5">
                <CheckCircle2
                  className={`mt-0.5 h-4 w-4 shrink-0 ${
                    step.done ? "text-emerald-600" : "text-slate-300"
                  }`}
                />
                <div>
                  <Link href={step.href} className="font-medium text-slate-900 hover:underline">
                    {step.title}
                  </Link>
                  <p className="text-xs text-slate-500">{step.desc}</p>
                </div>
              </li>
            ))}
          </ol>

          <div className="border-t border-slate-100 pt-3 text-xs text-slate-500">
            <div className="flex justify-between py-0.5">
              <span>Published founder/company emails</span>
              <span className="font-mono font-medium text-slate-700">
                {m.publicly_confirmed_contacts} ({m.distinct_public_emails} unique)
              </span>
            </div>
            <div className="flex justify-between py-0.5">
              <span>Guessed pattern candidates</span>
              <span className="font-mono font-medium text-slate-700">
                {m.inferred_contacts}
              </span>
            </div>
            <div className="mt-2">
              <Link href="/data" className="text-xs font-medium text-slate-700 hover:underline">
                View full data & source audit →
              </Link>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
