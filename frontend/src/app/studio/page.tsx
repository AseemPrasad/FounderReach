"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Eye,
  ExternalLink,
  RefreshCw,
  Save,
  Send,
  Sparkles,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type {
  MatchItem,
  OutreachConfig,
  OutreachRecord,
  SavedEmailDraft,
} from "@/lib/types";
import { useProfileContext } from "@/components/ProfileContext";
import { ContactStatusBadge, ProviderBadge } from "@/components/Badges";

function EmailStudioInner() {
  const searchParams = useSearchParams();
  const initialFounderId = searchParams.get("founderId")
    ? Number(searchParams.get("founderId"))
    : null;
  const initialDraftId = searchParams.get("draftId")
    ? Number(searchParams.get("draftId"))
    : null;

  const { activeProfileId } = useProfileContext();

  const [matches, setMatches] = useState<MatchItem[]>([]);
  const [selectedFounderId, setSelectedFounderId] = useState<number | null>(
    initialFounderId
  );
  const [selectedMatch, setSelectedMatch] = useState<MatchItem | null>(null);
  const [drafts, setDrafts] = useState<SavedEmailDraft[]>([]);
  const [activeDraft, setActiveDraft] = useState<SavedEmailDraft | null>(null);
  const [outreachConfig, setOutreachConfig] = useState<OutreachConfig | null>(null);
  const [linkedOutreach, setLinkedOutreach] = useState<OutreachRecord | null>(null);

  const [objective, setObjective] = useState(
    "Introduce my background and request a brief 15-minute chat about engineering or product roles."
  );
  const [tone, setTone] = useState<
    "concise_professional" | "technical_direct" | "warm_respectful"
  >("concise_professional");

  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");

  const [previewData, setPreviewData] = useState<{
    to_email: string;
    subject: string;
    body: string;
    notice: string;
  } | null>(null);

  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    api.getOutreachConfig().then(setOutreachConfig).catch(() => {});
  }, []);

  useEffect(() => {
    if (!activeProfileId) return;
    api
      .getMatches(activeProfileId, { limit: 60 })
      .then((res) => {
        setMatches(res.matches);
        if (!selectedFounderId && res.matches.length > 0) {
          setSelectedFounderId(res.matches[0].founder.id);
        }
      })
      .catch(() => {});

    api
      .listDrafts({ user_profile_id: activeProfileId })
      .then((list) => {
        setDrafts(list);
        if (initialDraftId) {
          const found = list.find((d) => d.id === initialDraftId);
          if (found) {
            setActiveDraft(found);
            setSelectedFounderId(found.founder_id);
            setSubject(found.subject);
            setBody(found.body);
            setObjective(found.outreach_objective);
          }
        }
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeProfileId]);

  useEffect(() => {
    if (!activeProfileId || !selectedFounderId) {
      setSelectedMatch(null);
      return;
    }
    const existing = matches.find((m) => m.founder.id === selectedFounderId);
    if (existing) {
      setSelectedMatch(existing);
    } else {
      api
        .getFounderMatchDetail(activeProfileId, selectedFounderId)
        .then((res) => setSelectedMatch(res.match))
        .catch(() => setSelectedMatch(null));
    }
  }, [activeProfileId, selectedFounderId, matches]);

  const refreshDrafts = async () => {
    if (!activeProfileId) return;
    const list = await api.listDrafts({ user_profile_id: activeProfileId });
    setDrafts(list);
  };

  const handleGenerate = async () => {
    if (!activeProfileId || !selectedFounderId) return;
    setBusy("generate");
    setError(null);
    setNotice(null);
    setPreviewData(null);
    setLinkedOutreach(null);
    try {
      const created = await api.generateEmail({
        user_profile_id: activeProfileId,
        founder_id: selectedFounderId,
        outreach_objective: objective,
        tone,
      });
      setActiveDraft(created);
      setSubject(created.subject);
      setBody(created.body);
      await refreshDrafts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not generate email.");
    } finally {
      setBusy(null);
    }
  };

  const handleRegenerate = async () => {
    if (!activeDraft) return;
    setBusy("regenerate");
    setError(null);
    setNotice(null);
    try {
      const regen = await api.regenerateDraft(activeDraft.id, {
        outreach_objective: objective,
        tone,
      });
      setActiveDraft(regen);
      setSubject(regen.subject);
      setBody(regen.body);
      await refreshDrafts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not regenerate draft.");
    } finally {
      setBusy(null);
    }
  };

  const saveAndSyncOutreach = async (): Promise<OutreachRecord> => {
    if (!activeDraft) {
      throw new Error("Generate or open a draft first.");
    }
    const updatedDraft = await api.updateDraft(activeDraft.id, {
      subject,
      body,
      status: "REVIEWED",
    });
    setActiveDraft(updatedDraft);
    setSubject(updatedDraft.subject);
    setBody(updatedDraft.body);
    await refreshDrafts();

    if (linkedOutreach) {
      const updatedOut = await api.updateOutreach(linkedOutreach.id, {
        subject: updatedDraft.subject,
        body: updatedDraft.body,
      });
      setLinkedOutreach(updatedOut);
      return updatedOut;
    }

    const createdOut = await api.createOutreach({
      draft_id: updatedDraft.id,
      subject: updatedDraft.subject,
      body: updatedDraft.body,
      status: "READY_FOR_REVIEW",
    });
    setLinkedOutreach(createdOut);
    return createdOut;
  };

  const handleSaveDraft = async () => {
    setBusy("save");
    setError(null);
    setNotice(null);
    try {
      await saveAndSyncOutreach();
      setNotice("Draft saved and added to your Outreach Tracker.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save draft.");
    } finally {
      setBusy(null);
    }
  };

  const handlePreview = async () => {
    setBusy("preview");
    setError(null);
    setNotice(null);
    try {
      const rec = await saveAndSyncOutreach();
      const res = await api.previewOutreach(rec.id);
      setPreviewData({
        to_email: res.preview.to_email,
        subject: res.preview.subject,
        body: res.preview.body,
        notice: res.preview.notice,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not render preview.");
    } finally {
      setBusy(null);
    }
  };

  const handleTestSendSelf = async () => {
    setBusy("test-send");
    setError(null);
    setNotice(null);
    try {
      const rec = await saveAndSyncOutreach();
      const res = await api.testSendOutreach(rec.id);
      setLinkedOutreach(res.outreach);
      setNotice(res.delivery_note);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Test send failed.");
      }
    } finally {
      setBusy(null);
    }
  };

  if (!activeProfileId) {
    return (
      <div className="card p-8 text-center">
        <h1 className="text-lg font-semibold text-slate-900">Add your profile first</h1>
        <p className="mx-auto mt-1.5 max-w-md text-sm text-slate-600">
          Upload your resume or enter your background before drafting personalized emails.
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
            Email Studio
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Draft, edit, and review personalized outreach grounded in verified background overlap.
          </p>
        </div>
        <Link href="/tracker" className="btn-secondary text-xs">
          Outreach Tracker <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>

      {error && (
        <div className="card border-rose-200 bg-rose-50 p-4 text-sm text-rose-900">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-700" />
            <div>{error}</div>
          </div>
        </div>
      )}

      {notice && (
        <div className="card border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
            <div>{notice}</div>
          </div>
        </div>
      )}

      {/* Target & Generation Bar */}
      <section className="card p-4">
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Founder
            </label>
            <select
              value={selectedFounderId ?? ""}
              onChange={(e) => {
                setSelectedFounderId(Number(e.target.value));
                setActiveDraft(null);
                setLinkedOutreach(null);
                setPreviewData(null);
              }}
              className="input-field"
            >
              {matches.map((m) => (
                <option key={m.founder.id} value={m.founder.id}>
                  {m.founder.full_name} · {m.company.name} ({m.overall_score.toFixed(1)})
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-5">
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Goal of email
            </label>
            <input
              type="text"
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              className="input-field"
            />
          </div>

          <div className="lg:col-span-3">
            <label className="mb-1 block text-xs font-medium text-slate-600">Tone</label>
            <select
              value={tone}
              onChange={(e) =>
                setTone(
                  e.target.value as
                    | "concise_professional"
                    | "technical_direct"
                    | "warm_respectful"
                )
              }
              className="input-field"
            >
              <option value="concise_professional">Concise</option>
              <option value="technical_direct">Technical & direct</option>
              <option value="warm_respectful">Warm & respectful</option>
            </select>
          </div>
        </div>

        {selectedMatch && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3 text-xs">
            <div className="flex flex-wrap items-center gap-2 text-slate-600">
              <span className="font-medium text-slate-900">
                {selectedMatch.founder.full_name} ({selectedMatch.company.name})
              </span>
              <ContactStatusBadge
                status={selectedMatch.contact_summary.best_verification_status}
              />
              {selectedMatch.contact_summary.best_email && (
                <span className="font-mono text-slate-600">
                  {selectedMatch.contact_summary.best_email}
                </span>
              )}
            </div>

            <button
              type="button"
              onClick={() => void handleGenerate()}
              disabled={busy !== null}
              className="btn-primary px-3.5 py-1.5 text-xs"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {busy === "generate" ? "Writing..." : "Generate Email"}
            </button>
          </div>
        )}
      </section>

      {/* Main Editor + Compact Fact-Check & Rationale */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="card space-y-4 p-5 lg:col-span-7">
          {!activeDraft ? (
            <div className="py-10 text-center">
              <p className="text-sm font-medium text-slate-800">
                Click &ldquo;Generate Email&rdquo; to create a personalized draft
              </p>
              {drafts.length > 0 && (
                <div className="mx-auto mt-6 max-w-md space-y-1.5 text-left">
                  <div className="text-xs font-medium text-slate-500">
                    Or reopen a saved draft
                  </div>
                  {drafts.slice(0, 5).map((d) => (
                    <button
                      key={d.id}
                      type="button"
                      onClick={() => {
                        setActiveDraft(d);
                        setSelectedFounderId(d.founder_id);
                        setSubject(d.subject);
                        setBody(d.body);
                        setObjective(d.outreach_objective);
                        setPreviewData(null);
                      }}
                      className="flex w-full items-center justify-between rounded-md border border-slate-200 px-3 py-2 text-xs hover:bg-slate-50"
                    >
                      <span className="font-medium text-slate-900">
                        {d.founder_name} · {d.company_name}
                      </span>
                      <span className="text-slate-500">{d.subject.slice(0, 28)}…</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-semibold text-slate-900">
                    To: {activeDraft.founder_name} ({activeDraft.company_name})
                  </span>
                  <ProviderBadge
                    provider={activeDraft.generation_provider}
                    isLlm={activeDraft.is_llm_generated}
                  />
                </div>
                <button
                  type="button"
                  onClick={() => void handleRegenerate()}
                  disabled={busy !== null}
                  className="btn-secondary px-2.5 py-1 text-xs"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  {busy === "regenerate" ? "Rewriting..." : "Regenerate"}
                </button>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-slate-600">
                  Subject
                </label>
                <input
                  type="text"
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  className="input-field font-medium"
                />
              </div>

              <div>
                <div className="mb-1 flex items-center justify-between">
                  <label className="text-xs font-medium text-slate-600">Message</label>
                  <span className="text-xs text-slate-400">
                    {activeDraft.quality_assessment.word_count} words
                  </span>
                </div>
                <textarea
                  rows={11}
                  value={body}
                  onChange={(e) => setBody(e.target.value)}
                  className="input-field leading-relaxed"
                />
              </div>

              <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
                <button
                  type="button"
                  onClick={() => void handleSaveDraft()}
                  disabled={busy !== null}
                  className="btn-secondary"
                >
                  <Save className="h-4 w-4" />
                  {busy === "save" ? "Saving..." : "Save Draft"}
                </button>
                <button
                  type="button"
                  onClick={() => void handlePreview()}
                  disabled={busy !== null}
                  className="btn-secondary"
                >
                  <Eye className="h-4 w-4" />
                  Preview
                </button>
                <button
                  type="button"
                  onClick={() => void handleTestSendSelf()}
                  disabled={busy !== null}
                  className="btn-primary"
                >
                  <Send className="h-4 w-4" />
                  {busy === "test-send" ? "Sending..." : "Send Test Email"}
                </button>
              </div>

              <p className="text-xs text-slate-500">
                Test sends go only to{" "}
                <span className="font-mono font-medium text-slate-700">
                  {outreachConfig?.safe_test_recipient_email || "your configured test inbox"}
                </span>
                . Real founders are never emailed.
              </p>

              {previewData && (
                <div className="rounded-md border border-slate-200 bg-slate-50 p-4 text-xs">
                  <div className="flex items-center justify-between font-medium text-slate-900">
                    <span>Email Preview (not sent)</span>
                    <button
                      type="button"
                      onClick={() => setPreviewData(null)}
                      className="text-slate-500 hover:text-slate-900"
                    >
                      Close
                    </button>
                  </div>
                  <div className="mt-2 font-mono text-[11px] text-slate-600">
                    <div>To: {previewData.to_email}</div>
                    <div>Subject: {previewData.subject}</div>
                  </div>
                  <pre className="mt-2 whitespace-pre-wrap rounded border border-slate-200 bg-white p-3 font-sans text-xs leading-relaxed text-slate-800">
                    {previewData.body}
                  </pre>
                </div>
              )}
            </>
          )}
        </section>

        {/* Right Column: Fact Check & Sources */}
        <aside className="space-y-4 lg:col-span-5">
          {activeDraft ? (
            <>
              <div className="card p-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-slate-900">Fact Check</h2>
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                      activeDraft.quality_assessment.grounding_passed
                        ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                        : "border-rose-200 bg-rose-50 text-rose-800"
                    }`}
                  >
                    {activeDraft.quality_assessment.grounding_passed
                      ? "All facts grounded"
                      : "Review warnings"}
                  </span>
                </div>

                {activeDraft.unsupported_claim_warnings.length > 0 && (
                  <div className="mt-3 space-y-1.5">
                    {activeDraft.unsupported_claim_warnings.map((w, i) => (
                      <div
                        key={i}
                        className="flex items-start gap-1.5 rounded border border-rose-200 bg-rose-50 p-2 text-xs text-rose-900"
                      >
                        <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>{w}</span>
                      </div>
                    ))}
                  </div>
                )}

                {activeDraft.quality_assessment.ai_cliche_flags.length > 0 && (
                  <div className="mt-2.5 rounded border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900">
                    Generic phrasing: {activeDraft.quality_assessment.ai_cliche_flags.join(", ")}
                  </div>
                )}

                {activeDraft.claims_requiring_user_confirmation.length > 0 && (
                  <div className="mt-3 space-y-1.5">
                    <div className="text-xs font-medium text-slate-600">Double-check</div>
                    {activeDraft.claims_requiring_user_confirmation.map((c, i) => (
                      <div
                        key={i}
                        className="flex items-start gap-1.5 rounded bg-amber-50/70 p-2 text-xs text-amber-900"
                      >
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                        <span>{c}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="card p-4">
                <h2 className="text-sm font-semibold text-slate-900">
                  Personalization Used
                </h2>
                {activeDraft.personalization_points_used.length > 0 ? (
                  <ul className="mt-2 space-y-2 text-xs">
                    {activeDraft.personalization_points_used.map((pt, i) => (
                      <li key={i} className="rounded bg-slate-50 p-2.5">
                        <div className="font-medium text-slate-900">{pt.point}</div>
                        <div className="mt-0.5 text-slate-600">
                          {pt.user_fact} · {pt.founder_or_company_fact}
                        </div>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1.5 text-xs text-slate-500">
                    Draft focuses on company fit without claiming shared personal history.
                  </p>
                )}

                {activeDraft.evidence_references.some((r) => r.source_url) && (
                  <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-100 pt-3">
                    {activeDraft.evidence_references
                      .filter((r) => r.source_url)
                      .slice(0, 4)
                      .map((ref, i) => (
                        <a
                          key={i}
                          href={ref.source_url!}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:border-slate-400"
                        >
                          Source {i + 1} <ExternalLink className="h-3 w-3 text-slate-400" />
                        </a>
                      ))}
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="card p-5 text-xs text-slate-500">
              Fact checks, personalization points, and source links will appear here once you generate a draft.
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

export default function EmailStudioPage() {
  return (
    <Suspense fallback={<div className="card p-6 text-sm text-slate-500">Loading Email Studio...</div>}>
      <EmailStudioInner />
    </Suspense>
  );
}
