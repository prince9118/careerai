import { Logo } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";

export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="relative flex flex-1 flex-col items-center justify-center overflow-hidden px-4 py-12">
      <div aria-hidden className="pointer-events-none absolute inset-0 -z-10">
        <div className="absolute -top-32 left-1/2 size-[36rem] -translate-x-1/2 animate-float rounded-full bg-brand/30 blur-3xl" />
        <div className="absolute right-[-8rem] bottom-[-10rem] size-[28rem] animate-float rounded-full bg-brand/20 blur-3xl [animation-delay:-4s]" />
        <div className="absolute inset-0 bg-[radial-gradient(var(--border)_1px,transparent_1px)] [background-size:22px_22px] opacity-60 [mask-image:radial-gradient(ellipse_at_center,black,transparent_70%)]" />
      </div>
      <ThemeToggle className="absolute top-4 right-4" />
      <Logo className="mb-8 animate-fade-in text-lg" />
      <div className="w-full max-w-md animate-fade-up">{children}</div>
    </div>
  );
}
