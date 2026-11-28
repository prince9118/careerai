import Link from "next/link";
import {
  BriefcaseBusinessIcon,
  MessageSquareTextIcon,
  ScanSearchIcon,
  ShieldCheckIcon,
  SparklesIcon,
  UserRoundSearchIcon,
} from "lucide-react";

import { Logo } from "@/components/brand";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const candidateFeatures = [
  {
    icon: SparklesIcon,
    title: "Resume to profile in seconds",
    body: "Upload a resume; AI drafts your profile and you approve every change.",
  },
  {
    icon: ScanSearchIcon,
    title: "Matches you can trust",
    body: "Every recommendation shows matched skills, gaps and why it fits your preferences.",
  },
  {
    icon: MessageSquareTextIcon,
    title: "A career assistant",
    body: "Ask about roles, skill gaps and applications. It never acts without your confirmation.",
  },
];

const companyFeatures = [
  {
    icon: BriefcaseBusinessIcon,
    title: "Jobs, written with you",
    body: "Draft descriptions with AI and confirm the extracted requirements before publishing.",
  },
  {
    icon: UserRoundSearchIcon,
    title: "Ranked, explained shortlists",
    body: "Semantic talent search with a transparent score breakdown for every candidate.",
  },
  {
    icon: ShieldCheckIcon,
    title: "Privacy by design",
    body: "Candidates stay anonymous until they apply or accept your request. Every access is audited.",
  },
];

export default function LandingPage() {
  return (
    <div className="flex flex-1 flex-col">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-5 sm:px-6">
        <Logo />
        <nav className="flex items-center gap-2">
          <Link href="/login" className={buttonVariants({ variant: "ghost" })}>
            Log in
          </Link>
          <Link href="/register" className={buttonVariants()}>
            Get started
          </Link>
        </nav>
      </header>

      <main className="flex-1">
        <section className="mx-auto max-w-6xl px-4 pt-16 pb-20 text-center sm:px-6 sm:pt-24">
          <p className="mx-auto mb-5 w-fit rounded-full border px-3 py-1 text-xs text-muted-foreground">
            Two-sided AI recruitment
          </p>
          <h1 className="mx-auto max-w-3xl text-4xl font-semibold tracking-tight text-balance sm:text-6xl">
            The right job and the right hire, matched both ways.
          </h1>
          <p className="mx-auto mt-6 max-w-2xl text-lg text-pretty text-muted-foreground">
            CareerPilot matches candidates and companies on skills, experience and preferences in both
            directions, and explains every match.
          </p>
          <div className="mt-10 flex flex-col justify-center gap-3 sm:flex-row">
            <Link href="/register?type=candidate" className={cn(buttonVariants({ size: "lg" }), "h-11 px-6")}>
              I&apos;m looking for a job
            </Link>
            <Link
              href="/register?type=company"
              className={cn(buttonVariants({ size: "lg", variant: "outline" }), "h-11 px-6")}
            >
              I&apos;m hiring
            </Link>
          </div>
        </section>

        <section className="border-t bg-muted/40">
          <div className="mx-auto grid max-w-6xl gap-12 px-4 py-20 sm:px-6 lg:grid-cols-2">
            <FeatureColumn heading="For candidates" features={candidateFeatures} />
            <FeatureColumn heading="For companies" features={companyFeatures} />
          </div>
        </section>
      </main>

      <footer className="border-t">
        <div className="mx-auto flex max-w-6xl flex-col justify-between gap-2 px-4 py-6 text-sm text-muted-foreground sm:flex-row sm:px-6">
          <span>© 2026 CareerPilot</span>
          <span>Candidates control who sees their data.</span>
        </div>
      </footer>
    </div>
  );
}

function FeatureColumn({
  heading,
  features,
}: {
  heading: string;
  features: { icon: React.ComponentType<{ className?: string }>; title: string; body: string }[];
}) {
  return (
    <div>
      <h2 className="mb-6 text-sm font-medium tracking-wide text-muted-foreground uppercase">{heading}</h2>
      <ul className="space-y-6">
        {features.map(({ icon: Icon, title, body }) => (
          <li key={title} className="flex gap-4">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-lg border bg-background">
              <Icon className="size-5" />
            </span>
            <div>
              <h3 className="font-medium">{title}</h3>
              <p className="mt-1 text-sm text-muted-foreground">{body}</p>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
