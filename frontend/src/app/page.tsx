import Link from "next/link";
import { ArrowLeft, Library, PenLine, Store } from "lucide-react";
import { BrandLogo } from "@/components/brand-logo";
import { buttonVariants } from "@/components/ui/button";

const features = [
  { icon: Store, title: "פרופיל מותג", text: "מגדירים פעם אחת את הטון, הקהל והמילים שלא אומרים." },
  { icon: PenLine, title: "יצירת תוכן", text: "פוסטים, תסריטי רילס והנחיות לתמונות, בקול של העסק." },
  { icon: Library, title: "ספריית תוכן", text: "כל מה שנוצר במקום אחד, מוכן לעריכה ולפרסום." },
];

export default function Home() {
  return (
    <main className="flex flex-1 flex-col">
      <header className="flex items-center justify-between px-8 py-6">
        <BrandLogo />
        <Link href="/login" className={buttonVariants({ variant: "outline" })}>
          כניסה
        </Link>
      </header>

      <section className="mx-auto flex max-w-3xl flex-col items-center gap-6 px-8 py-20 text-center">
        <p className="text-sm font-semibold tracking-wide text-primary">סטודיו תוכן מבוסס AI</p>
        <h1 className="text-5xl font-bold leading-tight">
          התוכן של העסק שלך,
          <br />
          <span className="text-primary">פשוט מדויק יותר.</span>
        </h1>
        <p className="max-w-xl text-lg text-muted-foreground">
          יוצרים תוכן שמרגיש בדיוק כמו המותג שלכם, במהירות, בעקביות ובלי להתחיל כל פעם מחדש.
        </p>
        <div className="flex gap-3">
          <Link href="/register" className={buttonVariants({ className: "h-12 px-6 text-base" })}>
            מתחילים בחינם
            <ArrowLeft />
          </Link>
          <Link href="/login" className={buttonVariants({ variant: "outline", className: "h-12 px-6 text-base" })}>
            כבר יש לי חשבון
          </Link>
        </div>
      </section>

      <section className="mx-auto grid w-full max-w-5xl gap-6 px-8 pb-20 md:grid-cols-3">
        {features.map((feature) => (
          <div key={feature.title} className="flex flex-col gap-3 rounded-2xl border bg-card p-6">
            <feature.icon className="size-6 text-primary" />
            <h2 className="text-lg font-bold">{feature.title}</h2>
            <p className="text-muted-foreground">{feature.text}</p>
          </div>
        ))}
      </section>
    </main>
  );
}
