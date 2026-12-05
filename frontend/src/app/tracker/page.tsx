"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  Save,
  Search,
  Send,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import type { OutreachListResponse, OutreachRecord, OutreachStatus } from "@/lib/types";
import { ContactStatusBadge, OutreachStatusBadge } from "@/components/Badges";

const ALL_STATUSES: { value: OutreachStatus; label: string }[] = [
  { value: "DRAFT", label: "Draft" },
  { value: "READY_FOR_REVIEW", label: "Ready" },
  { value: "TEST_SENT", label: "Test sent" },
  { value: "REPLIED", label: "Replied" },
  { value: "FOLLOW_UP_NEEDED", label: "Follow-up" },
  { value: "CLOSED", label: "Closed" },
  { value: "FAILED", label: "Failed" },
];

export default function OutreachTrackerPage() {
  const [list, setList] = useState<OutreachListResponse | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [notesDraft, setNotesDraft] = useState<Record<number, string>>({});
  const [expanded, setExpanded] = useState<OutreachRecord | null>(null);
  const [previewModal, setPreviewModal] = useState<{
    outreachId: number;
    to_email: string;
    subject: string;
    body: string;
  } | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listOutreach({
        status: statusFilter || undefined,
        q: query || undefined,
      });
      setList(res);
      const nextNotes: Record<number, string> = {};
      for (const item of res.items) {
        nextNotes[item.id] = item.notes || "";
      }
      setNotesDraft(nextNotes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load outreach tracker.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter]);

  const handleStatusChange = async (id: number, status: OutreachStatus) => {
    setBusyId(id);
    setError(null);
    setNotice(null);
    try {
      await api.updateOutreach(id, { status });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update status.");
    } finally {
      setBusyId(null);
    }
  };

  const handleSaveNotes = async (id: number) => {
    setBusyId(id);
    setError(null);
    setNotice(null);
    try {
      await api.updateOutreach(id, { notes: notesDraft[id] ?? "" });
      await load();
      setNotice("Note saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save note.");
    } finally {
      setBusyId(null);
    }
  };

  const handlePreview = async (id: number) => {
    setBusyId(id);
    setError(null);
    try {
      const res = await api.previewOutreach(id);
      setPreviewModal({
        outreachId: id,
        to_email: res.preview.to_email,
        subject: res.preview.subject,
        body: res.preview.body,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview failed.");
    } finally {
      setBusyId(null);
    }
  };

  const handleTestSend = async (id: number) => {
    setBusyId(id);
    setError(null);
    setNotice(null);
    try {
      const res = await api.testSendOutreach(id);
      setNotice(res.delivery_note);
      await load();
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Test send failed.");
      }
      await load();
    } finally {
      setBusyId(null);
    }
  };

  const handleExpandHistory = async (id: number) => {
    if (expanded?.id === id) {
      setExpanded(null);
      return;
    }
    try {
      const full = await api.getOutreach(id);
      setExpanded(full);
    } catch {
      // ignore
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Outreach Tracker
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Keep track of drafted emails, test sends, and follow-up notes.
          </p>
        </div>
        <Link href="/studio" className="btn-primary">
          New Email Draft
        </Link>
      </div>

      {error && (
        <div className="card border-rose-200 bg-rose-50 p-4 text-sm text-rose-900">
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-700" />
            <span>{error}</span>
          </div>
        </div>
      )}

      {notice && (
        <div className="card border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
          <div className="flex items-start gap-2">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
            <span>{notice}</span>
          </div>
        </div>
      )}

      {list && (
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            onClick={() => setStatusFilter("")}
            className={`rounded-full border px-3 py-1 text-xs font-medium ${
              statusFilter === ""
                ? "border-slate-900 bg-slate-900 text-white"
                : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
            }`}
          >
            All ({Object.values(list.counts_by_status).reduce((a, b) => a + b, 0)})
          </button>
          {ALL_STATUSES.map((s) => (
            <button
              key={s.value}
              type="button"
              onClick={() => setStatusFilter(s.value)}
              className={`rounded-full border px-3 py-1 text-xs font-medium ${
                statusFilter === s.value
                  ? "border-slate-900 bg-slate-900 text-white"
                  : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
              }`}
            >
              {s.label} ({list.counts_by_status[s.value] || 0})
            </button>
          ))}
        </div>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void load();
        }}
        className="flex gap-2"
      >
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by founder, company, subject, or note..."
            className="input-field pl-9"
          />
        </div>
        <button type="submit" className="btn-secondary">
          Search
        </button>
      </form>

      {previewModal && (
        <div className="card border-slate-300 bg-slate-50 p-4 text-xs">
          <div className="flex items-center justify-between font-medium text-slate-900">
            <span>Email Preview (not sent)</span>
            <button
              type="button"
              onClick={() => setPreviewModal(null)}
              className="text-slate-500 hover:text-slate-900"
            >
              Close
            </button>
          </div>
          <div className="mt-2 font-mono text-[11px] text-slate-600">
            <div>To: {previewModal.to_email}</div>
            <div>Subject: {previewModal.subject}</div>
          </div>
          <pre className="mt-2 whitespace-pre-wrap rounded border border-slate-200 bg-white p-3 font-sans text-xs leading-relaxed text-slate-800">
            {previewModal.body}
          </pre>
        </div>
      )}

      {loading ? (
        <div className="card p-6 text-sm text-slate-500">Loading...</div>
      ) : !list || list.items.length === 0 ? (
        <div className="card p-8 text-center">
          <p className="text-sm font-medium text-slate-800">No outreach tracked yet</p>
          <p className="mt-1 text-xs text-slate-500">
            Draft an email in Email Studio and save it to start tracking your pipeline.
          </p>
          <Link href="/studio" className="btn-primary mt-4">
            Open Email Studio
          </Link>
        </div>
      ) : (
        <div className="space-y-3">
          {list.items.map((item) => (
            <article key={item.id} className="card p-4">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/founders/${item.founder.id}`}
                      className="text-sm font-semibold text-slate-900 hover:underline"
                    >
                      {item.founder.full_name}
                    </Link>
                    <span className="text-xs text-slate-500">
                      at <span className="font-medium text-slate-800">{item.company.name}</span>
                    </span>
                    <OutreachStatusBadge status={item.status} />
                  </div>

                  <div className="mt-1 text-sm text-slate-800">{item.subject}</div>

                  <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                    {item.contact && (
                      <span className="inline-flex items-center gap-1.5">
                        <span className="font-mono text-slate-700">{item.contact.email}</span>
                        <ContactStatusBadge status={item.contact.verification_status} />
                      </span>
                    )}
                    <span>Updated {item.last_updated_at.slice(0, 10)}</span>
                    {item.sent_at && (
                      <span className="text-emerald-700">
                        Test sent {item.sent_at.slice(0, 10)}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={item.status}
                    disabled={busyId === item.id}
                    onChange={(e) =>
                      void handleStatusChange(item.id, e.target.value as OutreachStatus)
                    }
                    className="rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800"
                  >
                    {ALL_STATUSES.map((s) => (
                      <option key={s.value} value={s.value}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => void handlePreview(item.id)}
                    disabled={busyId === item.id}
                    className="btn-secondary px-2.5 py-1.5 text-xs"
                  >
                    <Eye className="h-3.5 w-3.5" /> Preview
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleTestSend(item.id)}
                    disabled={busyId === item.id}
                    className="btn-primary px-2.5 py-1.5 text-xs"
                  >
                    <Send className="h-3.5 w-3.5" /> Test Send
                  </button>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3">
                <input
                  type="text"
                  value={notesDraft[item.id] ?? ""}
                  onChange={(e) =>
                    setNotesDraft({ ...notesDraft, [item.id]: e.target.value })
                  }
                  placeholder="Add a note..."
                  className="input-field flex-1 text-xs"
                />
                <button
                  type="button"
                  onClick={() => void handleSaveNotes(item.id)}
                  disabled={busyId === item.id}
                  className="btn-secondary px-2.5 py-1.5 text-xs"
                >
                  <Save className="h-3.5 w-3.5" /> Save
                </button>
                <button
                  type="button"
                  onClick={() => void handleExpandHistory(item.id)}
                  className="text-xs font-medium text-slate-500 hover:text-slate-900"
                >
                  {expanded?.id === item.id ? "Hide history" : "History"}
                </button>
              </div>

              {expanded?.id === item.id && expanded.events && (
                <div className="mt-2.5 rounded-md bg-slate-50 p-3 text-xs">
                  <ul className="space-y-1">
                    {expanded.events.map((ev) => (
                      <li key={ev.id} className="flex flex-wrap gap-2 text-slate-600">
                        <span className="font-mono text-[11px] text-slate-400">
                          {ev.created_at.slice(0, 16).replace("T", " ")}
                        </span>
                        <span className="font-medium text-slate-800">
                          {ev.event_type.replace(/_/g, " ").toLowerCase()}
                        </span>
                        <span>— {ev.detail}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </article>
          ))}

          <p className="pt-2 text-center text-xs text-slate-400">
            Statuses such as Replied and Follow-up are updated manually. Test sends go only to your configured test email.
          </p>
        </div>
      )}
    </div>
  );
}
