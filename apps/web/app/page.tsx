import Link from "next/link";
import { ArrowUpRightIcon, CheckIcon, PlusIcon, SparklesIcon } from "lucide-react";

import { Logo } from "@/components/brand";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const steps = [
  {
    verb: "Understands.",
    title: "Start with what you want.",
    body: "Upload a resume or describe the role. AI drafts the profile or the job, and you approve every change.",
  },
  {
    verb: "Matches.",
    title: "Both directions, one engine.",
    body: "Candidates see roles that fit them; companies see people who fit the role. Dealbreakers count on both sides.",
  },
  {
    verb: "Explains.",
    title: "Every score shows its working.",
    body: "Matched skills, gaps, experience and preferences, in plain words. Nothing hidden behind a number.",
  },
];

const principles = [
  {
    term: "Two-way",
    body: "A match has to work for the candidate and the company. One engine scores both directions.",
  },
  { term: "Explained", body: "Every recommendation lists the skills, experience and preferences behind it." },
  {
    term: "Consent",
    body: "Your data reaches an AI model only if you allow it. Otherwise everything still works.",
  },
  {
    term: "Anonymous",
    body: "Companies see skills and experience, not names, until a candidate applies or accepts.",
  },
];

const faqs = [
  {
    q: "Is it free for candidates?",
    a: "Yes. Build a profile, get explained recommendations, apply and track every application at no cost.",
  },
  {
    q: "Who can see my profile?",
    a: "Nobody, until you make it discoverable. Even then companies see an anonymous summary. Your name, contact details and resume are shared only with companies you apply to or accept.",
  },
  {
    q: "Does AI decide who gets hired?",
    a: "No. A transparent scoring engine ranks matches and shows its reasons. AI helps write and explain, and people make every decision.",
  },
  {
    q: "How do companies start?",
    a: "Create a company, invite your team, and post a role. CareerPilot drafts the description and suggests requirements for you to confirm.",
  },
];

export default function LandingPage() {
  return (
    <div className="relative flex flex-1 flex-col overflow-x-clip">
      <header className="sticky top-0 z-30 border-b border-transparent bg-background/80 backdrop-blur-xl">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Logo />
          <nav
            className="hidden items-center gap-7 text-sm text-muted-foreground md:flex"
            aria-label="Sections"
          >
            <a href="#how" className="transition-colors hover:text-foreground">
              How it works
            </a>
            <a href="#principles" className="transition-colors hover:text-foreground">
              Principles
            </a>
            <a href="#faq" className="transition-colors hover:text-foreground">
              Questions
            </a>
          </nav>
          <div className="flex items-center gap-2">
            <Link href="/login" className={buttonVariants({ variant: "ghost" })}>
              Log in
            </Link>
            <Link href="/register" className={cn(buttonVariants(), "group")}>
              Get started
              <ArrowUpRightIcon className="transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Hero */}
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-4 pt-14 pb-20 sm:px-6 lg:grid-cols-[1.05fr_1fr] lg:pt-24 lg:pb-28">
          <div className="stagger">
            <p className="mb-6 flex w-fit items-center gap-2 rounded-full border bg-card px-3 py-1 text-xs text-muted-foreground shadow-glow-sm">
              <span className="size-1.5 rounded-full bg-brand" />
              Two-sided AI recruitment
            </p>
            <h1 className="text-5xl leading-[1.02] font-normal tracking-tight text-balance sm:text-6xl lg:text-7xl">
              The right job. The right hire. <em>Matched</em> both ways.
            </h1>
            <p className="mt-6 max-w-xl text-lg text-pretty text-muted-foreground">
              CareerPilot matches people and roles on skills, experience and what each side wants next, and
              tells you why every match fits.
            </p>
            <div className="mt-9 flex flex-col gap-3 sm:flex-row">
              <Link
                href="/register?type=candidate"
                className={cn(buttonVariants({ size: "lg" }), "group h-12 rounded-xl px-6 text-base")}
              >
                Find your next role
                <ArrowUpRightIcon className="transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
              </Link>
              <Link
                href="/register?type=company"
                className={cn(
                  buttonVariants({ size: "lg", variant: "outline" }),
                  "h-12 rounded-xl px-6 text-base",
                )}
              >
                I&apos;m hiring
              </Link>
            </div>
            <p className="mt-5 text-sm text-muted-foreground">
              Free for candidates · You approve every AI change
            </p>
          </div>

          <HeroVisual />
        </section>

        {/* How it works */}
        <section id="how" className="scroll-mt-20 border-t bg-secondary/50">
          <div className="mx-auto max-w-6xl px-4 py-24 sm:px-6">
            <h2 className="max-w-2xl text-4xl tracking-tight sm:text-5xl">
              How it <em>works</em>.
            </h2>
            <ol className="stagger mt-14 grid gap-px overflow-hidden rounded-2xl border bg-border md:grid-cols-3">
              {steps.map((s, i) => (
                <li key={s.verb} className="group bg-card p-8 transition-colors hover:bg-background">
                  <span className="text-xs text-muted-foreground tabular-nums">0{i + 1}</span>
                  <p className="mt-6 font-heading text-3xl tracking-tight transition-colors group-hover:text-brand-ink">
                    {s.verb}
                  </p>
                  <h3 className="mt-6 font-sans text-base font-medium tracking-normal">{s.title}</h3>
                  <p className="mt-2 text-sm text-muted-foreground">{s.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Principles */}
        <section id="principles" className="scroll-mt-20">
          <div className="mx-auto grid max-w-6xl gap-12 px-4 py-24 sm:px-6 lg:grid-cols-[1fr_1.4fr]">
            <div>
              <h2 className="text-4xl tracking-tight sm:text-5xl">
                Built on <em>trust</em>.
              </h2>
              <p className="mt-4 max-w-sm text-muted-foreground">
                Recruitment runs on personal data. These rules are enforced in the product, down to the
                database.
              </p>
            </div>
            <dl className="stagger border-t">
              {principles.map((p) => (
                <div
                  key={p.term}
                  className="group grid gap-2 border-b py-6 transition-colors sm:grid-cols-[10rem_1fr] sm:items-baseline"
                >
                  <dt className="font-heading text-3xl tracking-tight transition-colors group-hover:text-brand-ink">
                    {p.term}
                  </dt>
                  <dd className="text-muted-foreground">{p.body}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        {/* FAQ */}
        <section id="faq" className="scroll-mt-20 border-t bg-secondary/50">
          <div className="mx-auto grid max-w-6xl gap-12 px-4 py-24 sm:px-6 lg:grid-cols-[1fr_1.4fr]">
            <h2 className="text-4xl tracking-tight sm:text-5xl">
              Common <em>questions</em>.
            </h2>
            <div className="border-t">
              {faqs.map((f, i) => (
                <details key={f.q} className="group border-b" open={i === 0}>
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-5 text-lg font-medium [&::-webkit-details-marker]:hidden">
                    {f.q}
                    <PlusIcon className="size-4 shrink-0 text-muted-foreground transition-transform duration-300 group-open:rotate-45" />
                  </summary>
                  <p className="animate-fade-in pb-6 text-muted-foreground">{f.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* Closing call to action */}
        <section className="relative overflow-hidden">
          <div aria-hidden className="pointer-events-none absolute inset-0 -z-10">
            <div className="absolute top-1/2 left-1/2 size-[40rem] -translate-1/2 animate-float rounded-full bg-brand/25 blur-3xl" />
          </div>
          <div className="mx-auto max-w-3xl px-4 py-28 text-center sm:px-6">
            <h2 className="text-5xl tracking-tight text-balance sm:text-6xl">
              Who will you <em>meet</em> next?
            </h2>
            <p className="mt-4 text-lg text-muted-foreground">Start with one profile, or one role.</p>
            <div className="mt-9 flex flex-col justify-center gap-3 sm:flex-row">
              <Link
                href="/register?type=candidate"
                className={cn(buttonVariants({ size: "lg" }), "h-12 rounded-xl px-6 text-base")}
              >
                I&apos;m looking for a job
              </Link>
              <Link
                href="/register?type=company"
                className={cn(
                  buttonVariants({ size: "lg", variant: "outline" }),
                  "h-12 rounded-xl px-6 text-base",
                )}
              >
                I&apos;m hiring
              </Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t">
        <div className="mx-auto flex max-w-6xl flex-col justify-between gap-4 px-4 py-8 text-sm text-muted-foreground sm:flex-row sm:items-center sm:px-6">
          <div className="flex items-center gap-3">
            <Logo className="text-base" />
            <span className="hidden sm:inline">· Explainable matching for both sides of hiring.</span>
          </div>
          <span>© 2026 CareerPilot</span>
        </div>
      </footer>
    </div>
  );
}

/** Product vignette: a match card and an assistant note over a warm glow. */
function HeroVisual() {
  return (
    <div className="relative mx-auto w-full max-w-md lg:max-w-none" aria-hidden>
      <div className="pointer-events-none absolute -inset-10 -z-10">
        <div className="absolute top-4 left-6 size-80 animate-float rounded-full bg-brand/45 blur-3xl" />
        <div className="absolute right-0 bottom-0 size-72 animate-float rounded-full bg-[oklch(0.72_0.17_50/0.35)] blur-3xl [animation-delay:-4s]" />
      </div>

      <div className="animate-fade-up rounded-2xl border bg-card p-5 shadow-glow [animation-delay:150ms]">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs text-muted-foreground">Recommended for you</p>
            <p className="mt-1 font-heading text-2xl tracking-tight">Senior Backend Engineer</p>
            <p className="text-sm text-muted-foreground">Remote · Full-time</p>
          </div>
          <span className="rounded-full bg-brand-soft px-2.5 py-1 text-xs font-medium text-brand-ink">
            86% · Strong
          </span>
        </div>
        <ul className="mt-5 grid gap-2 text-sm">
          {[
            "Has 3 of 3 required skills",
            "6 years of experience (role asks for 4–8)",
            "Remote, like you asked",
          ].map((t) => (
            <li key={t} className="flex items-center gap-2">
              <CheckIcon className="size-4 text-brand-ink" /> {t}
            </li>
          ))}
          <li className="flex items-center gap-2 text-muted-foreground">
            <span className="w-4 text-center">–</span> Kubernetes (nice to have)
          </li>
        </ul>
        <div className="mt-5 grid gap-1.5">
          {[
            ["Skills", 92],
            ["Experience", 100],
            ["Preferences", 75],
          ].map(([label, v]) => (
            <div key={label as string} className="grid grid-cols-[6rem_1fr] items-center gap-3 text-xs">
              <span className="text-muted-foreground">{label}</span>
              <span className="h-1.5 overflow-hidden rounded-full bg-muted">
                <span
                  className="block h-full origin-left animate-grow rounded-full bg-brand"
                  style={{ width: `${v}%` }}
                />
              </span>
            </div>
          ))}
        </div>
      </div>

      <div className="relative -mt-4 ml-auto w-[85%] animate-fade-up rounded-2xl border bg-card/95 p-4 shadow-glow-sm backdrop-blur [animation-delay:350ms] sm:-mr-6">
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <SparklesIcon className="size-3.5 text-brand-ink" /> Career assistant
        </p>
        <p className="mt-1.5 text-sm">
          This role fits your Python and PostgreSQL work. Adding Kubernetes would lift 4 more matches. Want a
          cover letter draft?
        </p>
      </div>
    </div>
  );
}
