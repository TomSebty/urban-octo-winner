import { Sparkles } from "lucide-react";

export function BrandLogo() {
  return (
    <div className="flex items-center gap-3 text-xl font-bold">
      <span className="flex size-10 items-center justify-center rounded-xl bg-primary text-primary-foreground">
        <Sparkles className="size-5" />
      </span>
      BrandVoice
    </div>
  );
}