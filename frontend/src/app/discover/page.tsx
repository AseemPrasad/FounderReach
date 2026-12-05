"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Mail, Search, SlidersHorizontal } from "lucide-react";
import { api } from "@/lib/api";
import type { MatchesResponse } from "@/lib/types";
import { useProfileContext } from "@/components/ProfileContext";
import { ContactStatusBadge, IndiaClassBadge } from "@/components/Badges";

export default function DiscoverFoundersPage() {
  const { activeProfileId, activeProfileSummary, loadingProfiles } = useProfileContext();

  const [data, setData] = useState<MatchesResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState("");
  const [industry, setIndustry] = useState("");
  const [city, setCity] = useState("");
  const [indiaClass, setIndiaClass] = useState("");
  const [contactStatus, setContactStatus] = useState("");
  const [onlyPublic, setOnlyPublic] = useState(false);
  const [showWeights, setShowWeights] = useState(false);

  const [weights, setWeights] = useState({
    skills: 0.3,
    eduExp: 0.2,
    industry: 0.2,
    background: 0.15,
    geo: 0.15,
  });

  const fetchMatches = async () => {
    if (!activeProfileId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getMatches(activeProfileId, {
        q: query || undefined,
        industry: industry || undefined,
        city: city || undefined,
        india_classification: indiaClass || undefined,
        contact_status: contactStatus || undefined,
        only_public_email: onlyPublic,
        w_skills: weights.skills,
        w_edu_exp: weights.eduExp,
        w_industry: weights.industry,
        w_background: weights.background,
        w_geo: weights.geo,
        limit: 80,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load founders.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (activeProfileId) {
      void fetchMatches();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProfileId, indiaClass, contactStatus, onlyPublic]);

  if (loadingProfiles) {
    return <div className="card p-6 text-sm text-slate-500">Loading...</div>;
  }

  if (!activeProfileId) {
    return (
      <div className="card p-8 text-center">
        <h1 className="text-lg font-semibold text-slate-900">
          Add your profile to rank founders
        </h1>
        <p className="mx-auto mt-1.5 max-w-md text-sm text-slate-600">
          Upload your resume or enter your background to see which Indian startup founders overlap with your skills, education, and interests.
        </p>
        <Link href="/profile" className="btn-primary mt-5">
          Go to My Profile <ArrowRight className="h-4 w-4" />
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Discover Founders
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Ranked for <span className="font-medium text-slate-900">{activeProfileSummary?.full_name}</span> based on shared background and company fit.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowWeights((s) => !s)}
          className="btn-secondary text-xs"
        >
          <SlidersHorizontal className="h-3.5 w-3.5" />
          {showWeights ? "Hide Weights" : "Match Weights"}
        </button>
      </div>

      {/* Search & Filters */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void fetchMatches();
        }}
        className="card space-y-3 p-4"
      >
        <div className="grid grid-cols-1 gap-2.5 md:grid-cols-12">
          <div className="relative md:col-span-4">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search founder, startup, or skill..."
              className="input-field pl-9"
            />
          </div>
          <input
            type="text"
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            placeholder="Sector (e.g. Fintech)"
            className="input-field md:col-span-2"
          />
          <input
            type="text"
            value={city}
            onChange={(e) => setCity(e.target.value)}
            placeholder="City (e.g. Bengaluru)"
            className="input-field md:col-span-2"
          />
          <select
            value={indiaClass}
            onChange={(e) => setIndiaClass(e.target.value)}
            className="input-field md:col-span-2"
          >
            <option value="">All locations</option>
            <option value="india_hq">India HQ</option>
            <option value="india_operating_presence">India Office</option>
            <option value="indian_founded_foreign_hq">Indian-Founded</option>
          </select>
          <button type="submit" className="btn-primary md:col-span-2">
            Search
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-2.5">
          <div className="flex flex-wrap items-center gap-4">
            <select
              value={contactStatus}
              onChange={(e) => setContactStatus(e.target.value)}
              className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-700"
            >
              <option value="">Any email status</option>
              <option value="PUBLICLY_CONFIRMED">Published email</option>
              <option value="INFERRED">Guessed pattern</option>
            </select>

            <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={onlyPublic}
                onChange={(e) => setOnlyPublic(e.target.checked)}
                className="rounded border-slate-300"
              />
              <span>Published emails only</span>
            </label>
          </div>

          <span className="text-xs text-slate-500">
            {data?.total_matches ?? 0} founders
          </span>
        </div>

        {showWeights && (
          <div className="grid grid-cols-1 gap-3 border-t border-slate-200 pt-3 sm:grid-cols-5">
            {(
              [
                ["skills", "Skills"],
                ["eduExp", "Education & Past Cos"],
                ["industry", "Sector"],
                ["background", "Projects & Bio"],
                ["geo", "Location"],
              ] as const
            ).map(([key, label]) => (
              <div key={key}>
                <label className="flex justify-between text-xs text-slate-600">
                  <span>{label}</span>
                  <span className="font-mono">{Math.round(weights[key] * 100)}%</span>
                </label>
                <input
                  type="range"
                  min={0}
                  max={0.8}
                  step={0.05}
                  value={weights[key]}
                  onChange={(e) =>
                    setWeights({ ...weights, [key]: Number(e.target.value) })
                  }
                  className="mt-1 w-full"
                />
              </div>
            ))}
          </div>
        )}
      </form>

      {error && (
        <div className="card border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          {error}
        </div>
      )}

      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="card h-32 animate-pulse bg-slate-100" />
          ))}
        </div>
      ) : data && data.matches.length === 0 ? (
        <div className="card p-8 text-center text-sm text-slate-600">
          No founders match those filters. Try clearing a filter and searching again.
        </div>
      ) : (
        <div className="space-y-3">
          {data?.matches.map((item) => (
            <article key={item.founder.id} className="card p-5 transition-colors hover:border-slate-300">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/founders/${item.founder.id}`}
                      className="text-base font-semibold text-slate-900 hover:underline"
                    >
                      {item.founder.full_name}
                    </Link>
                    <span className="text-sm text-slate-500">
                      {item.founder.current_role || "Founder"} at{" "}
                      <span className="font-medium text-slate-800">{item.company.name}</span>
                    </span>
                    <IndiaClassBadge classification={item.company.india_classification} />
                    {item.company.batch && (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                        YC {item.company.batch}
                      </span>
                    )}
                  </div>

                  <p className="mt-1.5 line-clamp-2 text-sm text-slate-600">
                    {item.company.description || "No company overview listed."}
                  </p>

                  <div className="mt-2 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-slate-500">
                    <span>{item.company.industry || "Startup"}</span>
                    <span>·</span>
                    <span>{item.company.headquarters || "Location unknown"}</span>
                  </div>
                </div>

                <div className="flex shrink-0 flex-col items-end gap-2">
                  <div
                    title={item.score_scale_note}
                    className="rounded-md bg-slate-100 px-2.5 py-1 text-right"
                  >
                    <span className="font-mono text-base font-semibold text-slate-900">
                      {item.overall_score.toFixed(1)}
                    </span>
                    <span className="ml-1 text-[11px] text-slate-500">match</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Link
                      href={`/founders/${item.founder.id}`}
                      className="btn-secondary px-3 py-1.5 text-xs"
                    >
                      Profile
                    </Link>
                    <Link
                      href={`/studio?founderId=${item.founder.id}`}
                      className="btn-primary px-3 py-1.5 text-xs"
                    >
                      <Mail className="h-3.5 w-3.5" /> Write Email
                    </Link>
                  </div>
                </div>
              </div>

              {/* Grounded Match Reasons & Contact */}
              <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
                <div className="min-w-0 flex-1">
                  {item.positive_commonalities.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {item.positive_commonalities.slice(0, 3).map((c, ci) => (
                        <span
                          key={ci}
                          className="rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-700"
                        >
                          {c.summary}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-xs text-slate-500">
                      {item.potential_relevance[0] || "Sparse public profile — open profile for details."}
                    </span>
                  )}
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  <ContactStatusBadge
                    status={item.contact_summary.best_verification_status}
                  />
                  {item.contact_summary.best_email && (
                    <span className="font-mono text-xs text-slate-600">
                      {item.contact_summary.best_email}
                    </span>
                  )}
                </div>
              </div>
            </article>
          ))}

          <p className="pt-2 text-center text-xs text-slate-400">
            Match scores reflect profile overlap on a 0–100 relevance scale (not a probability of reply). Missing public info is scored neutrally.
          </p>
        </div>
      )}
    </div>
  );
}
