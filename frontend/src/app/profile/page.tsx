"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileUp,
  Plus,
  Save,
  Trash2,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { SavedProfile, StructuredProfile } from "@/lib/types";
import { useProfileContext } from "@/components/ProfileContext";
import { ProviderBadge } from "@/components/Badges";

function csvToList(value: string): string[] {
  return value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function listToCsv(values: string[]): string {
  return values.join(", ");
}

export default function MyProfilePage() {
  const { profiles, activeProfileId, setActiveProfileId, refreshProfiles } =
    useProfileContext();

  const [mode, setMode] = useState<"pdf" | "manual">("pdf");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [manualText, setManualText] = useState("");
  const [inputName, setInputName] = useState("");
  const [inputEmail, setInputEmail] = useState("");
  const [inputInterests, setInputInterests] = useState("");
  const [inputGeos, setInputGeos] = useState("");
  const [inputObjectives, setInputObjectives] = useState("");

  const [current, setCurrent] = useState<SavedProfile | null>(null);
  const [editProfile, setEditProfile] = useState<StructuredProfile | null>(null);
  const [editEmail, setEditEmail] = useState("");
  const [showRawText, setShowRawText] = useState(false);

  const [extracting, setExtracting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loadingSaved, setLoadingSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const loadProfileById = async (id: number) => {
    setLoadingSaved(true);
    setError(null);
    try {
      const loaded = await api.getProfile(id);
      setCurrent(loaded);
      setEditProfile(loaded.profile);
      setEditEmail(loaded.user_email || "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load saved profile.");
    } finally {
      setLoadingSaved(false);
    }
  };

  useEffect(() => {
    if (activeProfileId !== null) {
      void loadProfileById(activeProfileId);
    }
  }, [activeProfileId]);

  const handlePdfSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pdfFile) {
      setError("Select a PDF resume to upload.");
      return;
    }
    setExtracting(true);
    setError(null);
    setSuccess(null);
    try {
      const created = await api.uploadCvPdf({
        file: pdfFile,
        fullName: inputName || undefined,
        userEmail: inputEmail || undefined,
        industryInterests: inputInterests || undefined,
        geographicPreferences: inputGeos || undefined,
        careerObjectives: inputObjectives || undefined,
      });
      setCurrent(created);
      setEditProfile(created.profile);
      setEditEmail(created.user_email || "");
      await refreshProfiles(created.id);
      setSuccess("Resume extracted. Review the details below and click Save Profile.");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Could not read this PDF file.");
      }
    } finally {
      setExtracting(false);
    }
  };

  const handleManualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (manualText.trim().length < 20) {
      setError("Add a few sentences describing your background (at least 20 characters).");
      return;
    }
    setExtracting(true);
    setError(null);
    setSuccess(null);
    try {
      const created = await api.submitManualProfile({
        full_name: inputName || undefined,
        user_email: inputEmail || undefined,
        raw_profile_text: manualText,
        industry_interests: csvToList(inputInterests),
        geographic_preferences: csvToList(inputGeos),
        career_objectives: inputObjectives || undefined,
      });
      setCurrent(created);
      setEditProfile(created.profile);
      setEditEmail(created.user_email || "");
      await refreshProfiles(created.id);
      setSuccess("Profile extracted. Review the details below and click Save Profile.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not parse profile.");
    } finally {
      setExtracting(false);
    }
  };

  const handleSaveReview = async () => {
    if (!current || !editProfile) return;
    setSaving(true);
    setError(null);
    setSuccess(null);
    try {
      const saved = await api.saveReviewedProfile(current.id, {
        user_email: editEmail || null,
        profile: editProfile,
        confirm_reviewed: true,
      });
      setCurrent(saved);
      setEditProfile(saved.profile);
      await refreshProfiles(saved.id);
      setSuccess("Profile saved. You can now explore ranked founder matches.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            My Profile
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Upload your resume or paste your background, then confirm the extracted facts used for matching.
          </p>
        </div>
        {current && (
          <Link href="/discover" className="btn-primary">
            Discover Founders <ArrowRight className="h-4 w-4" />
          </Link>
        )}
      </div>

      {error && (
        <div className="card border-rose-200 bg-rose-50 p-4 text-sm text-rose-900">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-700" />
            <div>{error}</div>
          </div>
        </div>
      )}

      {success && (
        <div className="card border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
            <div>{success}</div>
          </div>
        </div>
      )}

      {/* Upload / Manual Input + Saved Profiles */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <section className="card p-5 lg:col-span-2">
          <div className="mb-4 flex items-center gap-2 border-b border-slate-100 pb-3">
            <button
              type="button"
              onClick={() => setMode("pdf")}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                mode === "pdf"
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              Upload PDF Resume
            </button>
            <button
              type="button"
              onClick={() => setMode("manual")}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                mode === "manual"
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              Paste Background
            </button>
          </div>

          <form
            onSubmit={mode === "pdf" ? handlePdfSubmit : handleManualSubmit}
            className="space-y-4"
          >
            {mode === "pdf" ? (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Resume (PDF)
                </label>
                <input
                  type="file"
                  accept="application/pdf,.pdf"
                  onChange={(e) => setPdfFile(e.target.files?.[0] ?? null)}
                  className="block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 file:mr-3 file:rounded file:border-0 file:bg-slate-100 file:px-3 file:py-1 file:text-xs file:font-medium file:text-slate-800"
                />
              </div>
            ) : (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Background / Resume Text
                </label>
                <textarea
                  rows={6}
                  value={manualText}
                  onChange={(e) => setManualText(e.target.value)}
                  placeholder="Paste your resume or describe your education, prior roles, projects, and skills..."
                  className="input-field"
                />
              </div>
            )}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Target Sectors
                </label>
                <input
                  type="text"
                  value={inputInterests}
                  onChange={(e) => setInputInterests(e.target.value)}
                  placeholder="Fintech, AI, Developer Tools"
                  className="input-field"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Preferred Cities
                </label>
                <input
                  type="text"
                  value={inputGeos}
                  onChange={(e) => setInputGeos(e.target.value)}
                  placeholder="Bengaluru, Mumbai, Remote"
                  className="input-field"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  What are you looking for?
                </label>
                <input
                  type="text"
                  value={inputObjectives}
                  onChange={(e) => setInputObjectives(e.target.value)}
                  placeholder="e.g. Backend engineering role at a Series A startup"
                  className="input-field"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Your Email (optional)
                </label>
                <input
                  type="email"
                  value={inputEmail}
                  onChange={(e) => setInputEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="input-field"
                />
              </div>
            </div>

            <button type="submit" disabled={extracting} className="btn-primary">
              <FileUp className="h-4 w-4" />
              {extracting
                ? "Extracting..."
                : mode === "pdf"
                ? "Extract Resume"
                : "Extract Background"}
            </button>
          </form>
        </section>

        <section className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900">Saved Profiles</h2>
          {profiles.length === 0 ? (
            <p className="mt-3 text-xs text-slate-500">
              Your uploaded profiles will appear here so you can reopen them anytime.
            </p>
          ) : (
            <div className="mt-3 space-y-2">
              {profiles.map((p) => {
                const selected = current?.id === p.id;
                return (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => {
                      setActiveProfileId(p.id);
                      void loadProfileById(p.id);
                    }}
                    className={`w-full rounded-md border p-2.5 text-left transition-colors ${
                      selected
                        ? "border-slate-900 bg-slate-50"
                        : "border-slate-200 bg-white hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-slate-900">
                        {p.full_name}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          p.review_status === "REVIEWED"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-amber-50 text-amber-800"
                        }`}
                      >
                        {p.review_status === "REVIEWED" ? "Saved" : "Review"}
                      </span>
                    </div>
                    <div className="mt-0.5 text-xs text-slate-500">
                      {p.source_filename || "Manual profile"}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </section>
      </div>

      {/* Review & Edit Structured Profile */}
      {loadingSaved && (
        <div className="card p-6 text-sm text-slate-500">Loading profile...</div>
      )}

      {current && editProfile && !loadingSaved && (
        <section className="card p-6">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-lg font-semibold text-slate-900">
                Review Your Extracted Profile
              </h2>
              <ProviderBadge
                provider={current.extraction_provider}
                isLlm={current.is_llm_extracted}
              />
              {current.review_status === "REVIEWED" ? (
                <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-800">
                  Confirmed
                </span>
              ) : (
                <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-900">
                  Needs review
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowRawText((s) => !s)}
                className="btn-secondary text-xs"
              >
                {showRawText ? (
                  <>
                    <ChevronUp className="h-3.5 w-3.5" /> Hide resume text
                  </>
                ) : (
                  <>
                    <ChevronDown className="h-3.5 w-3.5" /> View resume text
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={() => void handleSaveReview()}
                disabled={saving}
                className="btn-primary"
              >
                <Save className="h-4 w-4" />
                {saving ? "Saving..." : "Save Profile"}
              </button>
            </div>
          </div>

          {showRawText && (
            <div className="mt-4 rounded-md border border-slate-200 bg-slate-50 p-3">
              <div className="mb-1.5 text-xs font-medium text-slate-600">
                Extracted text from {current.source_filename || "your input"}
              </div>
              <pre className="max-h-60 overflow-auto whitespace-pre-wrap font-mono text-xs leading-relaxed text-slate-700">
                {current.raw_extracted_text}
              </pre>
            </div>
          )}

          <div className="mt-5 space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Full Name
                </label>
                <input
                  type="text"
                  value={editProfile.full_name}
                  onChange={(e) =>
                    setEditProfile({ ...editProfile, full_name: e.target.value })
                  }
                  className="input-field"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Email
                </label>
                <input
                  type="email"
                  value={editEmail}
                  onChange={(e) => setEditEmail(e.target.value)}
                  className="input-field"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Summary
              </label>
              <textarea
                rows={2}
                value={editProfile.professional_summary}
                onChange={(e) =>
                  setEditProfile({
                    ...editProfile,
                    professional_summary: e.target.value,
                  })
                }
                className="input-field"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Career Goal
              </label>
              <input
                type="text"
                value={editProfile.career_objectives}
                onChange={(e) =>
                  setEditProfile({
                    ...editProfile,
                    career_objectives: e.target.value,
                  })
                }
                className="input-field"
              />
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Skills
                </label>
                <input
                  type="text"
                  value={listToCsv(editProfile.technical_skills)}
                  onChange={(e) =>
                    setEditProfile({
                      ...editProfile,
                      technical_skills: csvToList(e.target.value),
                    })
                  }
                  className="input-field"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Domain Expertise
                </label>
                <input
                  type="text"
                  value={listToCsv(editProfile.domain_expertise)}
                  onChange={(e) =>
                    setEditProfile({
                      ...editProfile,
                      domain_expertise: csvToList(e.target.value),
                    })
                  }
                  className="input-field"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Industry Interests
                </label>
                <input
                  type="text"
                  value={listToCsv(editProfile.industry_interests)}
                  onChange={(e) =>
                    setEditProfile({
                      ...editProfile,
                      industry_interests: csvToList(e.target.value),
                    })
                  }
                  className="input-field"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-700">
                  Preferred Cities
                </label>
                <input
                  type="text"
                  value={listToCsv(editProfile.geographic_preferences)}
                  onChange={(e) =>
                    setEditProfile({
                      ...editProfile,
                      geographic_preferences: csvToList(e.target.value),
                    })
                  }
                  className="input-field"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-700">
                Past Companies
              </label>
              <input
                type="text"
                value={listToCsv(editProfile.previous_organizations)}
                onChange={(e) =>
                  setEditProfile({
                    ...editProfile,
                    previous_organizations: csvToList(e.target.value),
                  })
                }
                className="input-field"
              />
            </div>

            {/* Education */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold text-slate-700">Education</label>
                <button
                  type="button"
                  onClick={() =>
                    setEditProfile({
                      ...editProfile,
                      education: [
                        ...editProfile.education,
                        { degree: "", institution: "", year_or_period: "" },
                      ],
                    })
                  }
                  className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-950"
                >
                  <Plus className="h-3.5 w-3.5" /> Add
                </button>
              </div>
              {editProfile.education.map((edu, idx) => (
                <div
                  key={idx}
                  className="grid grid-cols-1 gap-2 rounded-md border border-slate-200 bg-slate-50 p-2.5 sm:grid-cols-7"
                >
                  <input
                    type="text"
                    placeholder="Degree"
                    value={edu.degree}
                    onChange={(e) => {
                      const next = [...editProfile.education];
                      next[idx] = { ...next[idx], degree: e.target.value };
                      setEditProfile({ ...editProfile, education: next });
                    }}
                    className="input-field sm:col-span-2"
                  />
                  <input
                    type="text"
                    placeholder="School / University"
                    value={edu.institution}
                    onChange={(e) => {
                      const next = [...editProfile.education];
                      next[idx] = { ...next[idx], institution: e.target.value };
                      setEditProfile({ ...editProfile, education: next });
                    }}
                    className="input-field sm:col-span-3"
                  />
                  <input
                    type="text"
                    placeholder="Years"
                    value={edu.year_or_period}
                    onChange={(e) => {
                      const next = [...editProfile.education];
                      next[idx] = { ...next[idx], year_or_period: e.target.value };
                      setEditProfile({ ...editProfile, education: next });
                    }}
                    className="input-field sm:col-span-1"
                  />
                  <button
                    type="button"
                    onClick={() =>
                      setEditProfile({
                        ...editProfile,
                        education: editProfile.education.filter((_, i) => i !== idx),
                      })
                    }
                    className="inline-flex items-center justify-center rounded border border-slate-200 bg-white text-slate-400 hover:text-rose-600"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>

            {/* Experience */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold text-slate-700">Experience</label>
                <button
                  type="button"
                  onClick={() =>
                    setEditProfile({
                      ...editProfile,
                      work_experience: [
                        ...editProfile.work_experience,
                        { role: "", organization: "", duration: "", highlights: [] },
                      ],
                    })
                  }
                  className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-950"
                >
                  <Plus className="h-3.5 w-3.5" /> Add
                </button>
              </div>
              {editProfile.work_experience.map((exp, idx) => (
                <div
                  key={idx}
                  className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-2.5"
                >
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-7">
                    <input
                      type="text"
                      placeholder="Role"
                      value={exp.role}
                      onChange={(e) => {
                        const next = [...editProfile.work_experience];
                        next[idx] = { ...next[idx], role: e.target.value };
                        setEditProfile({ ...editProfile, work_experience: next });
                      }}
                      className="input-field sm:col-span-2"
                    />
                    <input
                      type="text"
                      placeholder="Company"
                      value={exp.organization}
                      onChange={(e) => {
                        const next = [...editProfile.work_experience];
                        next[idx] = { ...next[idx], organization: e.target.value };
                        setEditProfile({ ...editProfile, work_experience: next });
                      }}
                      className="input-field sm:col-span-3"
                    />
                    <input
                      type="text"
                      placeholder="Dates"
                      value={exp.duration}
                      onChange={(e) => {
                        const next = [...editProfile.work_experience];
                        next[idx] = { ...next[idx], duration: e.target.value };
                        setEditProfile({ ...editProfile, work_experience: next });
                      }}
                      className="input-field sm:col-span-1"
                    />
                    <button
                      type="button"
                      onClick={() =>
                        setEditProfile({
                          ...editProfile,
                          work_experience: editProfile.work_experience.filter(
                            (_, i) => i !== idx
                          ),
                        })
                      }
                      className="inline-flex items-center justify-center rounded border border-slate-200 bg-white text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                  <input
                    type="text"
                    placeholder="Key highlights (semicolon-separated)"
                    value={exp.highlights.join("; ")}
                    onChange={(e) => {
                      const next = [...editProfile.work_experience];
                      next[idx] = {
                        ...next[idx],
                        highlights: e.target.value
                          .split(";")
                          .map((s) => s.trim())
                          .filter(Boolean),
                      };
                      setEditProfile({ ...editProfile, work_experience: next });
                    }}
                    className="input-field text-xs"
                  />
                </div>
              ))}
            </div>

            {/* Projects */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold text-slate-700">Projects</label>
                <button
                  type="button"
                  onClick={() =>
                    setEditProfile({
                      ...editProfile,
                      projects: [
                        ...editProfile.projects,
                        { name: "", description: "", technologies: [] },
                      ],
                    })
                  }
                  className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-950"
                >
                  <Plus className="h-3.5 w-3.5" /> Add
                </button>
              </div>
              {editProfile.projects.map((proj, idx) => (
                <div
                  key={idx}
                  className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-2.5"
                >
                  <div className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Project name"
                      value={proj.name}
                      onChange={(e) => {
                        const next = [...editProfile.projects];
                        next[idx] = { ...next[idx], name: e.target.value };
                        setEditProfile({ ...editProfile, projects: next });
                      }}
                      className="input-field flex-1"
                    />
                    <input
                      type="text"
                      placeholder="Tech stack"
                      value={listToCsv(proj.technologies)}
                      onChange={(e) => {
                        const next = [...editProfile.projects];
                        next[idx] = {
                          ...next[idx],
                          technologies: csvToList(e.target.value),
                        };
                        setEditProfile({ ...editProfile, projects: next });
                      }}
                      className="input-field flex-1"
                    />
                    <button
                      type="button"
                      onClick={() =>
                        setEditProfile({
                          ...editProfile,
                          projects: editProfile.projects.filter((_, i) => i !== idx),
                        })
                      }
                      className="inline-flex items-center justify-center rounded border border-slate-200 bg-white px-2 text-slate-400 hover:text-rose-600"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                  <input
                    type="text"
                    placeholder="What you built"
                    value={proj.description}
                    onChange={(e) => {
                      const next = [...editProfile.projects];
                      next[idx] = { ...next[idx], description: e.target.value };
                      setEditProfile({ ...editProfile, projects: next });
                    }}
                    className="input-field text-xs"
                  />
                </div>
              ))}
            </div>

            {editProfile.inferred_skills_and_interests.length > 0 && (
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3.5">
                <div className="text-xs font-medium text-slate-700">
                  Inferred from your resume (separate from explicit facts)
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {editProfile.inferred_skills_and_interests.map((item, idx) => (
                    <span
                      key={idx}
                      title={item.basis}
                      className="rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-xs text-slate-700"
                    >
                      {item.value}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
