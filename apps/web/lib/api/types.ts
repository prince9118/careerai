import type { components } from "./schema";

type Schemas = components["schemas"];

export type Me = Schemas["Me"];
export type CompanyOut = Schemas["CompanyOut"];
export type MemberOut = Schemas["MemberOut"];
export type InvitationOut = Schemas["InvitationOut"];
export type InvitationPreview = Schemas["InvitationPreview"];
export type AuditEntry = Schemas["AuditEntry"];
export type CompanyRole = Schemas["CompanyRole"];
export type AccountType = Me["account_type"];

/** RFC 7807 problem body returned by the API on every error. */
export type Problem = {
  type?: string;
  title?: string;
  status: number;
  code: string;
  detail: string;
  request_id?: string;
  errors?: { loc: (string | number)[]; msg: string; type: string }[];
};

export function isProblem(value: unknown): value is Problem {
  return (
    typeof value === "object" && value !== null && "code" in value && "status" in value && "detail" in value
  );
}

/** Field-level messages keyed by the last path segment (e.g. "email"). */
export function fieldErrors(problem: Problem | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  for (const e of problem?.errors ?? []) {
    const field = String(e.loc[e.loc.length - 1] ?? "");
    if (field && !out[field]) out[field] = e.msg.replace(/^Value error, /, "");
  }
  return out;
}

export function problemMessage(error: unknown, fallback = "Something went wrong. Please try again."): string {
  if (!isProblem(error)) return fallback;
  if (error.code === "validation_error" && error.errors?.length) {
    return "Please fix the highlighted fields.";
  }
  return error.detail || fallback;
}

export type ProfileOut = Schemas["ProfileOut"];
export type ProfileUpdate = Schemas["ProfileUpdate"];
export type ExperienceOut = Schemas["ExperienceOut"];
export type ExperienceIn = Schemas["ExperienceIn"];
export type EducationOut = Schemas["EducationOut"];
export type EducationIn = Schemas["EducationIn"];
export type CandidateSkillOut = Schemas["CandidateSkillOut"];
export type SkillIn = Schemas["SkillIn"];
export type Preferences = Schemas["Preferences"];
export type PrivacyOut = Schemas["PrivacyOut"];
export type ConsentOut = Schemas["ConsentOut"];
export type BlockedCompany = Schemas["BlockedCompany"];
export type ResumeOut = Schemas["ResumeOut"];

export type JobCard = Schemas["JobCard"];
export type JobDetail = Schemas["JobDetail"];
export type CompanyJobOut = Schemas["CompanyJobOut"];
export type JobIn = Schemas["JobIn"];
export type JobUpdate = Schemas["JobUpdate"];
export type RequirementIn = Schemas["RequirementIn"];
export type JobStatus = CompanyJobOut["status"];

export type ApplyResumeOut = Schemas["ApplyResumeOut"];
export type PreferencePatch = Schemas["PreferencePatch"];

/** Shape of ResumeOut.parsed_data (backend: app/ai/schemas.py ParsedResume). */
export type ParsedResume = {
  full_name?: string | null;
  email?: string | null;
  phone?: string | null;
  headline?: string | null;
  summary?: string | null;
  links?: string[];
  experiences?: {
    title: string;
    company_name: string;
    start_date?: string | null;
    end_date?: string | null;
    is_current?: boolean;
    description?: string | null;
  }[];
  educations?: { institution: string; degree?: string | null; field_of_study?: string | null }[];
  skills?: { name: string; years?: number | null }[];
  seniority?: string | null;
  _provider?: string;
};

export type MatchOut = Schemas["MatchOut"];
export type Recommendation = Schemas["Recommendation"];
export type TalentCard = Schemas["TalentCard"];
export type CandidateMatch = Schemas["CandidateMatch"];
export type CandidateView = Schemas["CandidateView"];
export type SkillGapReport = Schemas["SkillGapReport"];
export type TalentSearchIn = Schemas["TalentSearchIn"];
