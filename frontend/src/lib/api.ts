import type {
  DataSourcesResponse,
  FounderStandaloneResponse,
  MatchItem,
  MatchesResponse,
  OutreachConfig,
  OutreachListResponse,
  OutreachRecord,
  OutreachStatus,
  OverviewResponse,
  ProfileSummary,
  SavedEmailDraft,
  SavedProfile,
  StructuredProfile,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "";

export class ApiError extends Error {
  status: number;
  code?: string;
  detail?: unknown;

  constructor(message: string, status: number, code?: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.detail = detail;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    let code: string | undefined;
    let detail: unknown;
    try {
      const errBody = await res.json();
      detail = errBody?.detail ?? errBody;
      if (typeof detail === "string") {
        message = detail;
      } else if (detail && typeof detail === "object") {
        const d = detail as Record<string, unknown>;
        if (typeof d.message === "string") message = d.message;
        if (typeof d.error_code === "string") code = d.error_code;
      }
    } catch {
      // keep fallback status message
    }
    throw new ApiError(message, res.status, code, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  getOverview: (profileId?: number | null) =>
    requestJson<OverviewResponse>(
      profileId ? `/api/overview?profile_id=${profileId}` : "/api/overview"
    ),

  getDataSources: () => requestJson<DataSourcesResponse>("/api/data-sources"),

  listProfiles: () => requestJson<ProfileSummary[]>("/api/profiles"),

  getProfile: (profileId: number) => requestJson<SavedProfile>(`/api/profiles/${profileId}`),

  uploadCvPdf: async (params: {
    file: File;
    fullName?: string;
    userEmail?: string;
    industryInterests?: string;
    geographicPreferences?: string;
    careerObjectives?: string;
  }) => {
    const form = new FormData();
    form.append("file", params.file);
    if (params.fullName) form.append("full_name", params.fullName);
    if (params.userEmail) form.append("user_email", params.userEmail);
    if (params.industryInterests) form.append("industry_interests", params.industryInterests);
    if (params.geographicPreferences)
      form.append("geographic_preferences", params.geographicPreferences);
    if (params.careerObjectives) form.append("career_objectives", params.careerObjectives);
    return requestJson<SavedProfile>("/api/profiles/extract-pdf", {
      method: "POST",
      body: form,
    });
  },

  submitManualProfile: (payload: {
    full_name?: string;
    user_email?: string;
    raw_profile_text: string;
    industry_interests: string[];
    geographic_preferences: string[];
    career_objectives?: string;
  }) =>
    requestJson<SavedProfile>("/api/profiles/extract-manual", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  saveReviewedProfile: (
    profileId: number,
    payload: {
      user_email?: string | null;
      profile: StructuredProfile;
      confirm_reviewed: boolean;
    }
  ) =>
    requestJson<SavedProfile>(`/api/profiles/${profileId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getMatches: (
    profileId: number,
    filters?: {
      q?: string;
      india_classification?: string;
      industry?: string;
      city?: string;
      contact_status?: string;
      only_public_email?: boolean;
      w_skills?: number;
      w_edu_exp?: number;
      w_industry?: number;
      w_background?: number;
      w_geo?: number;
      limit?: number;
    }
  ) => {
    const sp = new URLSearchParams();
    if (filters?.q) sp.set("q", filters.q);
    if (filters?.india_classification) sp.set("india_classification", filters.india_classification);
    if (filters?.industry) sp.set("industry", filters.industry);
    if (filters?.city) sp.set("city", filters.city);
    if (filters?.contact_status) sp.set("contact_status", filters.contact_status);
    if (filters?.only_public_email) sp.set("only_public_email", "true");
    if (filters?.w_skills !== undefined) sp.set("w_skills", String(filters.w_skills));
    if (filters?.w_edu_exp !== undefined) sp.set("w_edu_exp", String(filters.w_edu_exp));
    if (filters?.w_industry !== undefined) sp.set("w_industry", String(filters.w_industry));
    if (filters?.w_background !== undefined) sp.set("w_background", String(filters.w_background));
    if (filters?.w_geo !== undefined) sp.set("w_geo", String(filters.w_geo));
    if (filters?.limit !== undefined) sp.set("limit", String(filters.limit));
    const qs = sp.toString();
    return requestJson<MatchesResponse>(`/api/matches/${profileId}${qs ? `?${qs}` : ""}`);
  },

  getFounderMatchDetail: (profileId: number, founderId: number) =>
    requestJson<{
      rank: number;
      total_ranked: number;
      weights_used: Record<string, number>;
      match: MatchItem;
    }>(`/api/matches/${profileId}/founders/${founderId}`),

  getFounderStandalone: (founderId: number) =>
    requestJson<FounderStandaloneResponse>(`/api/founders/${founderId}`),

  listDrafts: (params?: { user_profile_id?: number; founder_id?: number }) => {
    const sp = new URLSearchParams();
    if (params?.user_profile_id) sp.set("user_profile_id", String(params.user_profile_id));
    if (params?.founder_id) sp.set("founder_id", String(params.founder_id));
    const qs = sp.toString();
    return requestJson<SavedEmailDraft[]>(`/api/emails${qs ? `?${qs}` : ""}`);
  },

  getDraft: (draftId: number) => requestJson<SavedEmailDraft>(`/api/emails/${draftId}`),

  generateEmail: (payload: {
    user_profile_id: number;
    founder_id: number;
    contact_id?: number | null;
    outreach_objective: string;
    tone: "concise_professional" | "technical_direct" | "warm_respectful";
  }) =>
    requestJson<SavedEmailDraft>("/api/emails/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  updateDraft: (
    draftId: number,
    payload: {
      subject: string;
      body: string;
      contact_id?: number | null;
      status: "DRAFT" | "REVIEWED";
    }
  ) =>
    requestJson<SavedEmailDraft>(`/api/emails/${draftId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  regenerateDraft: (
    draftId: number,
    payload: {
      outreach_objective?: string;
      tone?: "concise_professional" | "technical_direct" | "warm_respectful";
    }
  ) =>
    requestJson<SavedEmailDraft>(`/api/emails/${draftId}/regenerate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getOutreachConfig: () => requestJson<OutreachConfig>("/api/outreach/config"),

  listOutreach: (params?: { status?: string; q?: string }) => {
    const sp = new URLSearchParams();
    if (params?.status) sp.set("status", params.status);
    if (params?.q) sp.set("q", params.q);
    const qs = sp.toString();
    return requestJson<OutreachListResponse>(`/api/outreach${qs ? `?${qs}` : ""}`);
  },

  getOutreach: (outreachId: number) => requestJson<OutreachRecord>(`/api/outreach/${outreachId}`),

  createOutreach: (payload: {
    draft_id?: number;
    founder_id?: number;
    contact_id?: number | null;
    user_profile_id?: number | null;
    subject?: string;
    body?: string;
    status?: OutreachStatus;
    notes?: string;
  }) =>
    requestJson<OutreachRecord>("/api/outreach", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  updateOutreach: (
    outreachId: number,
    payload: {
      subject?: string;
      body?: string;
      status?: OutreachStatus;
      notes?: string;
    }
  ) =>
    requestJson<OutreachRecord>(`/api/outreach/${outreachId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  previewOutreach: (outreachId: number) =>
    requestJson<{
      outreach_id: number;
      outreach_status: string;
      preview: {
        dispatch_state: string;
        to_email: string;
        from_email: string;
        subject: string;
        body: string;
        raw_rfc2822: string;
        intended_founder_name: string;
        intended_company_name: string;
        intended_founder_contact: string | null;
        notice: string;
      };
    }>(`/api/outreach/${outreachId}/preview`, { method: "POST" }),

  testSendOutreach: (outreachId: number, requestedRecipient?: string) =>
    requestJson<{
      dispatch_state: string;
      test_recipient_email: string;
      delivery_note: string;
      outreach: OutreachRecord;
    }>(`/api/outreach/${outreachId}/test-send`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(
        requestedRecipient ? { requested_recipient: requestedRecipient } : {}
      ),
    }),
};
