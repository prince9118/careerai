import { Logo } from "@/components/brand";

export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center bg-muted/40 px-4 py-12">
      <Logo className="mb-8 text-lg" />
      <div className="w-full max-w-md">{children}</div>
    </div>
  );
}
