import type { Metadata } from "next";

import { CompletenessCard } from "@/components/candidate/completeness-card";
import { serverApi } from "@/lib/api/server";

import { BasicsForm } from "./basics-form";
import { EducationSection } from "./education-section";
import { ExperienceSection } from "./experience-section";
import { PreferencesSection } from "./preferences-form";
import { SkillsEditor } from "./skills-editor";

export const metadata: Metadata = { title: "Profile" };

export default async function ProfilePage() {
  const api = await serverApi();
  const [profile, experiences, educations, skills, preferences] = await Promise.all([
    api.GET("/api/v1/candidates/me/profile"),
    api.GET("/api/v1/candidates/me/experiences"),
    api.GET("/api/v1/candidates/me/educations"),
    api.GET("/api/v1/candidates/me/skills"),
    api.GET("/api/v1/candidates/me/preferences"),
  ]);
  if (!profile.data || !preferences.data) throw new Error("Failed to load profile");

  return (
    <div className="grid gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Your profile</h1>
        <p className="text-sm text-muted-foreground">
          Companies only see your full profile after you apply or accept their request.
        </p>
      </div>
      <CompletenessCard profile={profile.data} />
      <BasicsForm profile={profile.data} />
      <ExperienceSection items={experiences.data ?? []} />
      <SkillsEditor initial={skills.data ?? []} />
      <EducationSection items={educations.data ?? []} />
      <PreferencesSection initial={preferences.data} />
    </div>
  );
}
