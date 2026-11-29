import Link from "next/link";
import { ArrowUpRightIcon, PlusIcon } from "lucide-react";

import { Logo } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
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
            <ThemeToggle />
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
        <section className="mx-auto grid max-w-6xl items-center gap-10 px-4 pt-12 pb-16 sm:px-6 lg:min-h-[calc(100svh-4rem)] lg:grid-cols-[1fr_1.1fr] lg:pt-0 lg:pb-0">
          <div className="stagger max-w-xl">
            <h1 className="text-[3.4rem] leading-[1.02] font-normal tracking-tight sm:text-7xl">
              Every match, <em>explained</em>.
            </h1>
            <p className="mt-7 max-w-md text-lg leading-relaxed text-pretty text-muted-foreground">
              CareerPilot matches people and roles on skills, experience and what each side wants next. It
              remembers your preferences and tells you why every match fits.
            </p>
            <div className="mt-9">
              <Link
                href="/register"
                className={cn(buttonVariants({ size: "lg" }), "group h-12 rounded-xl px-6 text-base")}
              >
                Get started
                <ArrowUpRightIcon className="transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
              </Link>
            </div>
            <p className="mt-5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
              <span>Start with your resume. Free for candidates.</span>
              <span aria-hidden className="hidden h-3.5 w-px bg-border sm:block" />
              <Link
                href="/register?type=company"
                className="text-foreground underline-offset-4 transition-colors hover:text-brand-ink hover:underline"
              >
                Hiring? Post a role
              </Link>
            </p>
          </div>

          <MatchDiagram />
        </section>

        {/* How it works */}
        <section id="how" className="scroll-mt-20 border-t">
          <div className="mx-auto grid max-w-6xl gap-12 px-4 py-24 sm:px-6 lg:grid-cols-[1fr_2fr]">
            <h2 className="text-4xl tracking-tight sm:text-5xl">
              How it <em>works</em>.
            </h2>
            <ol className="grid gap-10 sm:grid-cols-3 sm:gap-8">
              {steps.map((s) => (
                <li key={s.verb} className="border-t border-foreground/80 pt-5">
                  <p className="font-heading text-2xl tracking-tight">{s.verb}</p>
                  <h3 className="mt-3 font-sans text-base font-medium tracking-normal">{s.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{s.body}</p>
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
            <dl className="border-t">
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

type Token = { label: string; note?: string; y: number };

const PROFILE: Token[] = [
  { label: "Python", note: "6 yrs", y: 96 },
  { label: "PostgreSQL", note: "5 yrs", y: 152 },
  { label: "AWS", note: "3 yrs", y: 208 },
  { label: "Remote", note: "preferred", y: 264 },
];
const ROLE: Token[] = [
  { label: "Python", note: "required", y: 96 },
  { label: "PostgreSQL", note: "required", y: 152 },
  { label: "Kubernetes", note: "optional", y: 208 },
  { label: "Remote", note: "role", y: 264 },
];
// [profile row, role row] pairs the engine matched.
const LINKS: [number, number][] = [
  [0, 0],
  [1, 1],
  [3, 3],
];

/**
 * The product's own mechanism, drawn exactly: a profile's skills on the left, a role's
 * requirements on the right, matched pairs joined, the gap marked, and the one-line reason.
 * Pure geometry (no picture), with a single draw-in as the page's one motion moment.
 */
function MatchDiagram() {
  const W = 168; // token width
  const H = 40; // token height
  const LX = 24; // left column x
  const RX = 368; // right column x
  return (
    <figure className="relative mx-auto w-full max-w-xl">
      <div
        aria-hidden
        className="absolute -inset-16 -z-10 bg-[radial-gradient(closest-side,oklch(0.8_0.15_70/0.5),oklch(0.8_0.15_70/0.16)_45%,transparent_72%)] blur-2xl"
      />
      <svg
        viewBox="0 0 560 400"
        className="w-full text-foreground"
        role="img"
        aria-labelledby="match-title match-desc"
      >
        <title id="match-title">Example match between a candidate profile and a role</title>
        <desc id="match-desc">
          Python, PostgreSQL and remote work match. Kubernetes is a nice-to-have the candidate does not list.
        </desc>

        <text x={LX} y="56" className="fill-muted-foreground font-sans text-[13px] max-sm:text-[20px]">
          Your profile
        </text>
        <text x={RX} y="56" className="fill-muted-foreground font-sans text-[13px] max-sm:hidden">
          Senior Backend Engineer
        </text>

        {/* Connections, drawn in once */}
        {LINKS.map(([a, b], i) => {
          const y1 = PROFILE[a]!.y + H / 2;
          const y2 = ROLE[b]!.y + H / 2;
          return (
            <path
              key={i}
              d={`M${LX + W} ${y1} C ${LX + W + 100} ${y1}, ${RX - 100} ${y2}, ${RX} ${y2}`}
              fill="none"
              stroke="var(--brand)"
              strokeWidth="3"
              strokeLinecap="round"
              pathLength={1}
              strokeDasharray="1"
              className="animate-draw"
              style={{ animationDelay: `${300 + i * 180}ms` }}
            />
          );
        })}

        {[
          { col: PROFILE, x: LX, side: "left" as const },
          { col: ROLE, x: RX, side: "right" as const },
        ].map(({ col, x, side }) =>
          col.map((t, i) => {
            const matched = LINKS.some(([a, b]) => (side === "left" ? a : b) === i);
            const gap = side === "right" && !matched;
            return (
              <g key={`${side}-${t.label}`} transform={`translate(${x} ${t.y})`}>
                <rect
                  width={W}
                  height={H}
                  rx="10"
                  fill={gap ? "transparent" : "var(--card)"}
                  stroke="currentColor"
                  strokeOpacity={matched ? 0.9 : 0.35}
                  strokeWidth="1.5"
                  strokeDasharray={gap ? "5 5" : undefined}
                />
                <text
                  x="14"
                  y="25"
                  className={`font-sans text-[15px] font-medium max-sm:text-[21px] ${matched ? "fill-current" : "fill-muted-foreground"}`}
                >
                  {t.label}
                </text>
                <text
                  x={W - 14}
                  y="25"
                  textAnchor="end"
                  className="fill-muted-foreground font-sans text-[12px] max-sm:hidden"
                >
                  {t.note}
                </text>
              </g>
            );
          }),
        )}

        {/* The gap, annotated */}
        <path
          className="max-sm:hidden"
          d={`M${RX - 14} ${208 + H / 2}h-34`}
          stroke="currentColor"
          strokeOpacity="0.35"
          strokeWidth="1.5"
          strokeDasharray="3 4"
        />
        <text
          x={RX - 54}
          y={208 + H / 2 + 4}
          textAnchor="end"
          className="fill-muted-foreground font-sans text-[12px] italic max-sm:hidden"
        >
          the one gap
        </text>

        {/* The verdict, in words */}
        <line x1={LX} x2={RX + W} y1="338" y2="338" stroke="currentColor" strokeOpacity="0.2" />
        <text x={LX} y="372" className="fill-current font-heading text-[24px] max-sm:text-[30px]">
          Strong match
        </text>
        <text
          x={RX + W}
          y="372"
          textAnchor="end"
          className="fill-muted-foreground font-sans text-[13px] max-sm:hidden"
        >
          2 of 2 required · remote, as you asked
        </text>
      </svg>
      <figcaption className="mt-2 text-right text-xs text-muted-foreground">Illustrative example</figcaption>
    </figure>
  );
}
