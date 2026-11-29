import Link from "next/link";
import {
  ArrowRightIcon,
  BriefcaseBusinessIcon,
  CheckIcon,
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

const steps = [
  { n: "01", title: "Profile", body: "A resume becomes a structured profile you control." },
  { n: "02", title: "Match", body: "One engine scores fit both ways and explains every score." },
  { n: "03", title: "Hire", body: "Apply, shortlist, interview and offer in one pipeline." },
];

export default function LandingPage() {
  return (
    <div className="relative flex flex-1 flex-col overflow-hidden">
      <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[46rem]">
        <div className="absolute -top-40 left-[12%] size-[32rem] animate-float rounded-full bg-brand/35 blur-3xl" />
        <div className="absolute top-20 right-[6%] size-[24rem] animate-float rounded-full bg-brand/25 blur-3xl [animation-delay:-5s]" />
        <div className="absolute inset-0 bg-[radial-gradient(var(--border)_1px,transparent_1px)] [background-size:24px_24px] [mask-image:linear-gradient(to_bottom,black,transparent)] opacity-70" />
      </div>

      <header className="mx-auto flex w-full max-w-6xl animate-fade-in items-center justify-between px-4 py-5 sm:px-6">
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
        <section className="stagger mx-auto max-w-6xl px-4 pt-16 pb-24 text-center sm:px-6 sm:pt-24">
          <p className="mx-auto mb-6 flex w-fit items-center gap-2 rounded-full border bg-background/70 px-3 py-1 text-xs font-medium shadow-glow-sm backdrop-blur">
            <span className="size-1.5 rounded-full bg-brand ring-4 ring-brand/30" />
            Two-sided AI recruitment
          </p>
          <h1 className="mx-auto max-w-4xl text-5xl font-extrabold tracking-tight text-balance sm:text-7xl">
            The right job and the right hire, <span className="marker">matched both ways.</span>
          </h1>
          <p className="mx-auto mt-6 max-w-2xl text-lg text-pretty text-muted-foreground">
            CareerPilot matches candidates and companies on skills, experience and preferences in both
            directions, and explains every match.
          </p>
          <div className="mt-10 flex flex-col justify-center gap-4 sm:flex-row">
            <Link
              href="/register?type=candidate"
              className={cn(buttonVariants({ size: "lg" }), "group h-12 px-6 text-base")}
            >
              I&apos;m looking for a job
              <ArrowRightIcon className="transition-transform group-hover:translate-x-0.5" />
            </Link>
            <Link
              href="/register?type=company"
              className={cn(buttonVariants({ size: "lg", variant: "outline" }), "h-12 px-6 text-base")}
            >
              I&apos;m hiring
            </Link>
          </div>
          <ul className="mx-auto mt-8 flex flex-wrap justify-center gap-x-6 gap-y-2 text-sm text-muted-foreground">
            {["Explainable scores", "You approve every AI change", "Anonymous until you apply"].map((t) => (
              <li key={t} className="flex items-center gap-1.5">
                <CheckIcon className="size-4 text-foreground" /> {t}
              </li>
            ))}
          </ul>
        </section>

        <section className="mx-auto max-w-6xl px-4 pb-20 sm:px-6">
          <ol className="stagger grid gap-4 sm:grid-cols-3">
            {steps.map((s) => (
              <li
                key={s.n}
                className="group rounded-2xl border bg-card p-6 shadow-glow-sm transition-[box-shadow,transform] duration-300 hover:-translate-y-1 hover:shadow-glow"
              >
                <span className="font-heading text-sm font-bold text-muted-foreground transition-colors group-hover:text-foreground">
                  {s.n}
                </span>
                <h2 className="mt-3 text-xl font-bold">{s.title}</h2>
                <p className="mt-1 text-sm text-muted-foreground">{s.body}</p>
              </li>
            ))}
          </ol>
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
      <h2 className="mb-6 text-sm font-semibold tracking-wide text-muted-foreground uppercase">{heading}</h2>
      <ul className="stagger space-y-6">
        {features.map(({ icon: Icon, title, body }) => (
          <li key={title} className="group flex gap-4">
            <span className="flex size-11 shrink-0 items-center justify-center rounded-xl border bg-background shadow-glow-sm transition-[background-color,box-shadow,transform] duration-300 group-hover:-rotate-6 group-hover:bg-brand group-hover:text-brand-foreground group-hover:shadow-glow">
              <Icon className="size-5" />
            </span>
            <div>
              <h3 className="font-semibold">{title}</h3>
              <p className="mt-1 text-sm text-muted-foreground">{body}</p>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
