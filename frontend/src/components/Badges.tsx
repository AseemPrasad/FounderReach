"use client";

import React from "react";

export function ContactStatusBadge({ status }: { status: string }) {
  const styles: Record<string, { cls: string; label: string; title: string }> = {
    PUBLICLY_CONFIRMED: {
      cls: "border-emerald-200 bg-emerald-50 text-emerald-800",
      label: "Published email",
      title: "Explicitly published on a public company or founder page",
    },
    DOMAIN_VALID: {
      cls: "border-sky-200 bg-sky-50 text-sky-800",
      label: "Domain valid",
      title: "Domain and mail server valid; mailbox ownership not publicly confirmed",
    },
    INFERRED: {
      cls: "border-amber-200 bg-amber-50 text-amber-800",
      label: "Guessed pattern",
      title: "Constructed from a common naming pattern (not publicly published)",
    },
    CATCH_ALL: {
      cls: "border-orange-200 bg-orange-50 text-orange-800",
      label: "Catch-all",
      title: "Domain may accept any address; mailbox existence is uncertain",
    },
    INVALID: {
      cls: "border-rose-200 bg-rose-50 text-rose-800",
      label: "Invalid",
      title: "Syntax or DNS domain resolution failed",
    },
    UNKNOWN: {
      cls: "border-slate-200 bg-slate-100 text-slate-600",
      label: "Unverified",
      title: "Insufficient evidence or DNS lookup inconclusive",
    },
  };
  const cfg = styles[status] ?? {
    cls: "border-slate-200 bg-slate-100 text-slate-600",
    label: "No email",
    title: "No contact address available",
  };
  return (
    <span
      title={cfg.title}
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${cfg.cls}`}
    >
      {cfg.label}
    </span>
  );
}

export function IndiaClassBadge({ classification }: { classification: string }) {
  const map: Record<string, { cls: string; label: string }> = {
    india_hq: {
      cls: "border-slate-200 bg-slate-100 text-slate-700",
      label: "India HQ",
    },
    india_operating_presence: {
      cls: "border-blue-200 bg-blue-50 text-blue-800",
      label: "India Office",
    },
    indian_founded_foreign_hq: {
      cls: "border-violet-200 bg-violet-50 text-violet-800",
      label: "Indian-Founded",
    },
    ambiguous: {
      cls: "border-amber-200 bg-amber-50 text-amber-800",
      label: "Location Unclear",
    },
  };
  const cfg = map[classification] ?? {
    cls: "border-slate-200 bg-slate-100 text-slate-700",
    label: classification,
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${cfg.cls}`}
    >
      {cfg.label}
    </span>
  );
}

export function OutreachStatusBadge({ status }: { status: string }) {
  const map: Record<string, { cls: string; label: string }> = {
    DRAFT: { cls: "border-slate-200 bg-slate-100 text-slate-700", label: "Draft" },
    READY_FOR_REVIEW: {
      cls: "border-blue-200 bg-blue-50 text-blue-800",
      label: "Ready",
    },
    TEST_SENT: {
      cls: "border-emerald-200 bg-emerald-50 text-emerald-800",
      label: "Test sent",
    },
    FAILED: { cls: "border-rose-200 bg-rose-50 text-rose-800", label: "Failed" },
    REPLIED: {
      cls: "border-teal-200 bg-teal-50 text-teal-800",
      label: "Replied",
    },
    FOLLOW_UP_NEEDED: {
      cls: "border-amber-200 bg-amber-50 text-amber-800",
      label: "Follow-up",
    },
    CLOSED: { cls: "border-slate-300 bg-slate-200 text-slate-800", label: "Closed" },
  };
  const cfg = map[status] ?? {
    cls: "border-slate-200 bg-slate-100 text-slate-700",
    label: status,
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${cfg.cls}`}
    >
      {cfg.label}
    </span>
  );
}

export function ProviderBadge({
  provider,
  isLlm,
}: {
  provider: string;
  isLlm: boolean;
}) {
  return (
    <span
      title={
        isLlm
          ? `Generated using ${provider}`
          : "Generated using deterministic fallback (no LLM key active)"
      }
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        isLlm
          ? "border-slate-200 bg-slate-100 text-slate-700"
          : "border-amber-200 bg-amber-50 text-amber-900"
      }`}
    >
      {isLlm ? "GPT-OSS 20B" : "Template fallback"}
    </span>
  );
}
