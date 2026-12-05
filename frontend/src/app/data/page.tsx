"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import type { DataSourcesResponse } from "@/lib/types";
import { ContactStatusBadge, IndiaClassBadge } from "@/components/Badges";

function pct(part: number, total: number): string {
  if (!total) return "0.0%";
  return `${((part / total) * 100).toFixed(1)}%`;
}

function humanizeKey(key: string): string {
  const map: Record<string, string> = {
    yc_oss: "Y Combinator Directory",
    wikipedia_non_yc: "Wikipedia (Non-YC Indian Startups)",
    yc_oss_api: "YC Directory JSON Feed",
    yc_company_page: "YC Company Profile Pages",
    official_website: "Official Company Websites",
    wikipedia_api: "Wikipedia Company Articles",
    wikipedia_company_infobox: "Wikipedia Infobox Founders",
    wikipedia_person_summary: "Wikipedia Founder Summaries",
    OFFICIAL_WEBSITE: "Official Website",
    PUBLIC_FOUNDER_PROFILE: "Public Founder Bio",
    PUBLIC_DOCUMENT: "Press / Public Document",
    INFERRED_PATTERN: "Guessed Pattern",
    MANUAL_ENTRY: "Manual Entry",
  };
  return map[key] ?? key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export default function DataSourcesPage() {
  const [data, setData] = useState<DataSourcesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getDataSources()
      .then(setData)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Could not load data audit.")
      )
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="card p-6 text-sm text-slate-500">Loading data & source audit...</div>;
  }
  if (error || !data) {
    return (
      <div className="card border-rose-200 bg-rose-50 p-5 text-sm text-rose-800">
        {error || "Could not load data audit."}
      </div>
    );
  }

  const ing = data.ingestion;
  const ct = data.contacts;
  const dq = data.data_quality;
  const latestRun = ing.latest_run || {};

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Data & Sources
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Transparency view of startup sourcing, provenance coverage, contact verification tiers, and missing-data statistics.
        </p>
      </div>

      {/* Summary Strip */}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
        <div className="card p-4">
          <div className="text-xs text-slate-500">Startups</div>
          <div className="mt-1 text-2xl font-semibold">{ing.total_companies}</div>
          <div className="mt-0.5 text-xs text-slate-500">{ing.companies_enriched} enriched</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">Founders</div>
          <div className="mt-1 text-2xl font-semibold">{ing.total_founders}</div>
          <div className="mt-0.5 text-xs text-slate-500">
            Across {ing.companies_with_founders} companies
          </div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">Source Records</div>
          <div className="mt-1 text-2xl font-semibold">{ing.total_sources}</div>
          <div className="mt-0.5 text-xs text-slate-500">With URL & timestamp</div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">Published Emails</div>
          <div className="mt-1 text-2xl font-semibold">{ct.distinct_public_emails}</div>
          <div className="mt-0.5 text-xs text-slate-500">
            {ct.distinct_personal_public_emails} direct · {ct.distinct_shared_public_inboxes} team inbox
          </div>
        </div>
        <div className="card p-4">
          <div className="text-xs text-slate-500">MX-Ready Domains</div>
          <div className="mt-1 text-2xl font-semibold">
            {ct.mx_valid_domains}/{ct.total_contact_domains}
          </div>
          <div className="mt-0.5 text-xs text-slate-500">
            API spend: ${ct.external_api_spend_usd.toFixed(2)}
          </div>
        </div>
      </div>

      {/* Classification & Source Coverage */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="card p-5">
          <h2 className="text-base font-semibold text-slate-900">
            India Classification
          </h2>
          <p className="mt-1 text-xs text-slate-500">
            Excluded {String(latestRun.non_india_south_asia_excluded ?? 0)} non-India South Asia startups from {String(latestRun.yc_total_retrieved ?? 0)} YC records.
          </p>
          <div className="mt-4 divide-y divide-slate-100 text-sm">
            {Object.entries(ing.classification_counts).map(([cls, count]) => (
              <div key={cls} className="flex items-center justify-between py-2.5">
                <IndiaClassBadge classification={cls} />
                <span className="font-mono text-xs text-slate-700">
                  {count} ({pct(count, ing.total_companies)})
                </span>
              </div>
            ))}
          </div>

          <h3 className="mt-5 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Dataset Origins
          </h3>
          <div className="mt-2 divide-y divide-slate-100 text-sm">
            {Object.entries(ing.origin_counts).map(([origin, count]) => (
              <div key={origin} className="flex items-center justify-between py-2 text-xs">
                <span className="text-slate-800">{humanizeKey(origin)}</span>
                <span className="font-mono text-slate-600">{count} startups</span>
              </div>
            ))}
          </div>
        </section>

        <section className="card p-5">
          <h2 className="text-base font-semibold text-slate-900">Source Provenance</h2>
          <div className="mt-4 divide-y divide-slate-100">
            {Object.entries(ing.source_type_counts).map(([stype, count]) => (
              <div key={stype} className="flex items-center justify-between py-2.5 text-xs">
                <span className="text-slate-800">{humanizeKey(stype)}</span>
                <span className="font-mono font-medium text-slate-700">{count} records</span>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Contact Discovery & Verification */}
      <section className="card p-5">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Contact Verification Breakdown
            </h2>
            <p className="mt-1 text-xs text-slate-600">{ct.honesty_note}</p>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-6 md:grid-cols-2">
          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
              Verification Status
            </h3>
            <div className="divide-y divide-slate-100">
              {(
                [
                  "PUBLICLY_CONFIRMED",
                  "DOMAIN_VALID",
                  "INFERRED",
                  "CATCH_ALL",
                  "UNKNOWN",
                  "INVALID",
                ] as const
              ).map((st) => {
                const cnt = ct.verification_status_counts[st] || 0;
                return (
                  <div key={st} className="flex items-center justify-between py-2">
                    <ContactStatusBadge status={st} />
                    <span className="font-mono text-xs text-slate-700">
                      {cnt} ({pct(cnt, ct.total_contacts)})
                    </span>
                  </div>
                );
              })}
            </div>
          </div>

          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
              Discovery Method
            </h3>
            <div className="divide-y divide-slate-100">
              {Object.entries(ct.discovery_method_counts).map(([method, cnt]) => (
                <div key={method} className="flex items-center justify-between py-2 text-xs">
                  <span className="text-slate-800">{humanizeKey(method)}</span>
                  <span className="font-mono text-slate-700">
                    {cnt} ({pct(cnt, ct.total_contacts)})
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Integrity & Missing Fields */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <section className="card p-5">
          <h2 className="text-base font-semibold text-slate-900">Quality Checks</h2>
          <div className="mt-3 divide-y divide-slate-100 text-xs">
            {Object.entries(dq.integrity).map(([check, violations]) => (
              <div key={check} className="flex items-center justify-between py-2">
                <span className="text-slate-700">{humanizeKey(check)}</span>
                <span
                  className={`inline-flex items-center gap-1 font-mono font-medium ${
                    violations === 0 ? "text-emerald-700" : "text-rose-700"
                  }`}
                >
                  {violations === 0 ? (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  ) : (
                    <AlertCircle className="h-3.5 w-3.5" />
                  )}
                  {violations}
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="card p-5">
          <h2 className="text-base font-semibold text-slate-900">
            Missing Startup Fields
          </h2>
          <div className="mt-3 divide-y divide-slate-100 text-xs">
            {Object.entries(dq.company_missing).map(([field, miss]) => (
              <div key={field} className="flex items-center justify-between py-2">
                <span className="text-slate-700">{humanizeKey(field)}</span>
                <span className="font-mono text-slate-600">
                  {miss} ({pct(miss, ing.total_companies)})
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="card p-5">
          <h2 className="text-base font-semibold text-slate-900">
            Missing Founder Fields
          </h2>
          <div className="mt-3 divide-y divide-slate-100 text-xs">
            {Object.entries(dq.founder_missing).map(([field, miss]) => (
              <div key={field} className="flex items-center justify-between py-2">
                <span className="text-slate-700">{humanizeKey(field)}</span>
                <span className="font-mono text-slate-600">
                  {miss} ({pct(miss, ing.total_founders)})
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
