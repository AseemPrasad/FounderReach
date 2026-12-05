export interface EducationEntry {
  degree: string;
  institution: string;
  year_or_period: string;
  evidence_quote?: string | null;
}

export interface WorkExperienceEntry {
  role: string;
  organization: string;
  duration: string;
  highlights: string[];
  evidence_quote?: string | null;
}

export interface ProjectEntry {
  name: string;
  description: string;
  technologies: string[];
  evidence_quote?: string | null;
}

export interface AchievementEntry {
  achievement: string;
  evidence_quote?: string | null;
}

export interface InferredItem {
  category: "skill" | "interest" | "domain";
  value: string;
  basis: string;
}

export interface StructuredProfile {
  full_name: string;
  professional_summary: string;
  education: EducationEntry[];
  work_experience: WorkExperienceEntry[];
  previous_organizations: string[];
  technical_skills: string[];
  domain_expertise: string[];
  projects: ProjectEntry[];
  industry_interests: string[];
  geographic_preferences: string[];
  career_objectives: string;
  relevant_achievements: AchievementEntry[];
  inferred_skills_and_interests: InferredItem[];
}

export interface SavedProfile {
  id: number;
  user_email: string | null;
  source_type: "PDF_UPLOAD" | "MANUAL_PROFILE";
  source_filename: string | null;
  raw_extracted_text: string;
  profile: StructuredProfile;
  extraction_provider: string;
  is_llm_extracted: boolean;
  fallback_reason: string | null;
  review_status: "PENDING_REVIEW" | "REVIEWED";
  reviewed_at: string | null;
  extraction_warnings: string[];
  created_at: string;
  updated_at: string;
}

export interface ProfileSummary {
  id: number;
  full_name: string;
  user_email: string | null;
  source_type: string;
  source_filename: string | null;
  extraction_provider: string;
  is_llm_extracted: boolean;
  review_status: "PENDING_REVIEW" | "REVIEWED";
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface FormattedContact {
  id: number | null;
  founder_id: number;
  email: string;
  discovery_method: string;
  discovery_source_label: string;
  verification_status:
    | "PUBLICLY_CONFIRMED"
    | "DOMAIN_VALID"
    | "INFERRED"
    | "CATCH_ALL"
    | "UNKNOWN"
    | "INVALID";
  verification_label: string;
  badge_variant: string;
  is_explicitly_published: boolean;
  is_inferred: boolean;
  confidence: number;
  checked_items: string[];
  unverified_items: string[];
  evidence: string;
  source_url: string | null;
  last_checked: string | null;
}

export interface ComponentScore {
  weight: number;
  status: "EVALUATED" | "MISSING_DATA";
  raw_score: number | null;
  effective_score: number;
  weighted_contribution: number;
  detail: string;
}

export interface Commonality {
  dimension: string;
  summary: string;
  user_evidence: string;
  founder_evidence: string;
}

export interface MatchItem {
  founder: {
    id: number;
    company_id: number;
    full_name: string;
    current_role: string | null;
    biography: string | null;
    education: string | null;
    previous_employers: string | null;
    skills: string | null;
    linkedin_url: string | null;
    profile_source_url: string;
  };
  company: {
    id: number;
    name: string;
    website: string | null;
    domain: string | null;
    description: string | null;
    industry: string | null;
    batch: string | null;
    headquarters: string | null;
    country: string | null;
    india_classification: string;
    india_classification_reason: string;
    active_status: string | null;
    primary_source_url: string;
    source_origin: string;
  };
  overall_score: number;
  score_scale_note: string;
  data_completeness: {
    observed_dimensions: number;
    total_dimensions: number;
    observed_weight_share: number;
    missing_prior_used: number;
  };
  component_scores: Record<string, ComponentScore>;
  supplementary_semantic: {
    method: string;
    score: number;
    shared_terms: string[];
  };
  positive_commonalities: Commonality[];
  missing_information: string[];
  potential_relevance: string[];
  contact_summary: {
    total_contacts: number;
    has_publicly_confirmed: boolean;
    best_email: string | null;
    best_verification_status: string;
    best_verification_label: string;
    best_confidence: number;
  };
  contacts: FormattedContact[];
  source_references: { url: string; source_type: string; entity_type: string }[];
}

export interface MatchesResponse {
  profile_id: number;
  profile_name: string;
  review_status: string;
  weights_used: Record<string, number>;
  total_matches: number;
  returned_count: number;
  offset: number;
  limit: number;
  facets: {
    india_classifications: string[];
    industries: string[];
    headquarters: string[];
    contact_statuses: string[];
  };
  matches: MatchItem[];
}

export interface FounderStandaloneResponse {
  founder: MatchItem["founder"];
  company: MatchItem["company"] | null;
  contacts: FormattedContact[];
  sources: {
    entity_type: string;
    source_url: string;
    source_type: string;
    retrieved_at: string;
    extraction_method: string;
    confidence: number;
    supporting_text: string | null;
  }[];
}

export interface PersonalizationPoint {
  point: string;
  user_fact: string;
  founder_or_company_fact: string;
  evidence_url: string | null;
}

export interface EvidenceReference {
  claim: string;
  source_type: string;
  source_url: string | null;
  snippet: string | null;
}

export interface SavedEmailDraft {
  id: number;
  user_profile_id: number;
  founder_id: number;
  contact_id: number | null;
  founder_name: string;
  founder_role: string | null;
  company_name: string;
  company_domain: string | null;
  selected_contact_email: string | null;
  selected_contact_status: string | null;
  outreach_objective: string;
  tone: string;
  subject: string;
  body: string;
  personalization_points_used: PersonalizationPoint[];
  evidence_references: EvidenceReference[];
  claims_requiring_user_confirmation: string[];
  unsupported_claim_warnings: string[];
  quality_assessment: {
    word_count: number;
    length_status: "CONCISE" | "TOO_SHORT" | "TOO_LONG";
    ai_cliche_flags: string[];
    unsupported_claims_count: number;
    grounding_passed: boolean;
    notes: string[];
  };
  generation_provider: string;
  is_llm_generated: boolean;
  fallback_reason: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export type OutreachStatus =
  | "DRAFT"
  | "READY_FOR_REVIEW"
  | "TEST_SENT"
  | "FAILED"
  | "REPLIED"
  | "FOLLOW_UP_NEEDED"
  | "CLOSED";

export interface OutreachRecord {
  id: number;
  founder_id: number;
  contact_id: number | null;
  draft_id: number | null;
  user_profile_id: number | null;
  founder: { id: number; full_name: string; current_role: string | null };
  company: { id: number; name: string; domain: string | null; headquarters: string | null };
  contact: {
    id: number;
    email: string;
    verification_status: string;
    discovery_method: string;
  } | null;
  subject: string;
  body: string;
  status: OutreachStatus;
  status_label: string;
  is_manual_status: boolean;
  test_recipient_email: string | null;
  last_send_mode: string | null;
  last_send_note: string | null;
  created_at: string;
  sent_at: string | null;
  last_updated_at: string;
  notes: string | null;
  automatic_reply_tracking: boolean;
  events?: { id: number; event_type: string; detail: string | null; created_at: string }[];
}

export interface OutreachListResponse {
  total: number;
  counts_by_status: Record<string, number>;
  automatic_reply_tracking: boolean;
  status_note: string;
  items: OutreachRecord[];
}

export interface OutreachConfig {
  safe_test_recipient_configured: boolean;
  safe_test_recipient_email: string | null;
  smtp_configured: boolean;
  send_mode: "SMTP_SELF_TEST" | "PREVIEW_ONLY";
  automatic_reply_tracking: boolean;
  safety_notice: string;
}

export interface OverviewResponse {
  metrics: {
    companies_total: number;
    companies_india_hq: number;
    founders_identified: number;
    contacts_total: number;
    publicly_confirmed_contacts: number;
    distinct_public_emails: number;
    inferred_contacts: number;
    matches_generated: number;
    drafts_created: number;
    outreach_records_total: number;
    test_emails_sent: number;
    outreach_failed: number;
  };
  profile_completion: {
    has_profile: boolean;
    profile_id: number | null;
    full_name: string | null;
    review_status: string | null;
    completed_sections: number;
    total_sections: number;
    completion_percent: number;
    missing_sections: string[];
  };
  saved_profiles_count: number;
  top_matches_preview: {
    founder_id: number;
    founder_name: string;
    founder_role: string | null;
    company_name: string;
    headquarters: string | null;
    industry: string | null;
    overall_score: number;
    commonalities_count: number;
    contact_status: string;
    best_email: string | null;
  }[];
  system: {
    llm_provider: string;
    groq_configured: boolean;
    groq_model: string;
    outreach_sending: OutreachConfig;
  };
}

export interface DataSourcesResponse {
  ingestion: {
    latest_run: Record<string, unknown> | null;
    total_companies: number;
    total_founders: number;
    total_sources: number;
    companies_enriched: number;
    companies_with_founders: number;
    classification_counts: Record<string, number>;
    origin_counts: Record<string, number>;
    source_type_counts: Record<string, number>;
    extraction_method_counts: Record<string, number>;
  };
  contacts: {
    latest_run: Record<string, unknown> | null;
    total_contacts: number;
    distinct_public_emails: number;
    distinct_personal_public_emails: number;
    distinct_shared_public_inboxes: number;
    verification_status_counts: Record<string, number>;
    discovery_method_counts: Record<string, number>;
    domain_valid_contacts: number;
    mx_valid_contacts: number;
    mx_valid_domains: number;
    total_contact_domains: number;
    external_api_spend_usd: number;
    honesty_note: string;
  };
  data_quality: {
    integrity: Record<string, number>;
    company_missing: Record<string, number>;
    founder_missing: Record<string, number>;
  };
}
