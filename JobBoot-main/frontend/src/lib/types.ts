// Types des réponses API JobBoot (miroir des serializers backend/app/main.py)

export interface UsageSummary {
  plan: string;
  is_owner: boolean;
  unlimited: boolean;
  used: {
    ai_tailorings_this_month: number;
    scrapes_today: number;
    email_applies_today: number;
    extension_autofills_this_month: number;
  };
  limits: {
    ai_tailorings_per_month: number;
    scrapes_per_day: number;
    email_applies_per_day: number;
    extension_autofills_per_month: number;
    max_tracked_jobs: number;
  };
}

export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  is_owner: boolean;
  plan: string;
  subscription_status: string;
  extension_api_key: string;
  extension_api_key_hint?: string;
  email_verified?: boolean;
  mfa_enabled?: boolean;
  preferred_lang: string;
  created_at: string;
  usage: UsageSummary;
}

export interface CandidateProfile {
  full_name: string;
  email: string;
  preferred_lang: string;
  phone: string;
  location: string;
  linkedin_url: string;
  portfolio_url: string;
  school: string;
  education_level: string;
  study_rhythm: string;
  availability_date: string;
  contract_duration: string;
  work_authorization: string;
  cv_filename: string;
  cv_stack: string[];
  has_cv: boolean;
  target_roles: string[];
  level: string;
  contract_types: string[];
  positive_keywords: string[];
  negative_keywords: string[];
  target_companies: string[];
  secondary_companies: string[];
  excluded_companies: string[];
  min_score: number;
  salary_min: number;
  ignore_non_alternance: boolean;
  daily_digest_enabled?: boolean;
  instant_alerts_enabled?: boolean;
  alert_min_score?: number;
  alert_webhook_url?: string;
  telegram_chat_id?: string;
  custom_qa: Record<string, unknown>;
}

export interface JobOffer {
  id: number;
  offer_hash: string;
  titre: string;
  entreprise: string;
  localisation: string;
  salaire: string;
  date_publication: string;
  url: string;
  apply_url: string;
  recruiter_email: string;
  description: string;
  type_contrat: string;
  source: string;
  stack_detectee: string[];
  score: number;
  score_breakdown: Record<string, unknown>;
  is_new: boolean;
  is_closed: boolean;
  ghost_risk?: {
    level: "fresh" | "aging" | "ghost" | "closed";
    age_days: number | null;
  };
  created_at: string;
}

export interface ApplicationRecord {
  id: number;
  job_id: number | null;
  offer_hash: string;
  titre: string;
  entreprise: string;
  url: string;
  channel: string;
  status: string;
  cover_letter: string;
  answers: Record<string, unknown>;
  notes: string;
  applied_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ScrapeRunSummary {
  id: number;
  status: string;
  total_raw: number;
  total_saved: number;
  stats: Record<string, unknown>;
  errors: string[];
  created_at: string;
}

export interface JobsResponse {
  jobs: JobOffer[];
  total: number;
  limit: number;
  offset: number;
  recent_runs: ScrapeRunSummary[];
}

export interface ApplicationsResponse {
  applications: ApplicationRecord[];
  total?: number;
  limit?: number;
  offset?: number;
}

export interface FreshnessResponse {
  checked: number;
  active: number;
  expired: number;
  unknown: number;
  expired_ids: number[];
}

export interface RotateKeyResponse {
  extension_api_key: string;
}

export interface LoginResponse {
  access_token?: string;
  token_type?: string;
  mfa_required?: boolean;
  mfa_token?: string;
  user?: AuthUser;
}

export interface MfaSetupResponse {
  secret: string;
  otpauth_url: string;
  backup_codes: string[];
}

export interface UserSessionItem {
  jti: string;
  ip: string;
  user_agent: string;
  created_at: string | null;
  last_seen_at: string | null;
  current: boolean;
}

export interface SessionsResponse {
  sessions: UserSessionItem[];
}

export interface AdminAnalytics {
  signups: { total: number; last_7d: number; last_30d: number };
  email_verified_users: number;
  mfa_users: number;
  events_30d: Record<string, number>;
  activation_30d: {
    scrape_started: number;
    tailor_generated: number;
    application_created: number;
  };
}

export interface TailoredApplication {
  provider: string;
  cover_letter: string;
  email_subject: string;
  match_summary: string;
  key_selling_points: string[];
  missing_keywords: string[];
  cv_highlights: string[];
  interview_questions: string[];
  screening_answers: Record<string, string>;
}

export interface DiscoverResponse {
  run_id: number;
  status: string;
  queue_mode?: string;
  total_raw: number;
  total_saved: number;
  stats: Record<string, unknown>;
  errors: string[];
}

export interface EmailApplyResponse {
  status: string;
  delivery: {
    status: string;
    to: string;
    subject: string;
    attachment?: string | null;
    message: string;
  };
}

export interface CheckoutResponse {
  mode?: string;
  url?: string;
  plan?: string;
}

export interface AdminOverview {
  total_users: number;
  total_jobs_tracked: number;
  total_applications: number;
  estimated_mrr_eur: number;
  plan_breakdown: Record<string, number>;
  users: Array<{
    id: number;
    email: string;
    full_name: string;
    is_owner: boolean;
    plan: string;
    subscription_status: string;
    created_at: string;
  }>;
}
