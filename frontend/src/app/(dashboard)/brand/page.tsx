"use client";

import { useEffect, useState, type KeyboardEvent, type SubmitEvent } from "react";
import { Lock, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, apiFetch } from "@/lib/api";

type BrandSummary = { id: number; name: string };
type BrandProfile = {
  id: number;
  name: string;
  business_type: string | null;
  tone: string | null;
  audience: string | null;
  banned_words: string[];
  can_edit: boolean;
};

export default function BrandPage() {
  // undefined = still loading, null = the user has no brand yet.
  const [profile, setProfile] = useState<BrandProfile | null | undefined>(undefined);
  const [words, setWords] = useState<string[]>([]);
  const [newWord, setNewWord] = useState("");
  const [saving, setSaving] = useState(false);

  async function load() {
    try {
      const brands = await apiFetch<BrandSummary[]>("/brands");
      if (brands.length === 0) return setProfile(null);
      const loaded = await apiFetch<BrandProfile>(`/brands/${brands[0].id}/profile`);
      setProfile(loaded);
      setWords(loaded.banned_words);
    } catch {
      toast.error("לא הצלחנו לטעון את פרופיל המותג");
    }
  }

  useEffect(() => {
    // Loading from the API when the page opens; state is only set after the request returns.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, []);

  async function createBrand(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    const name = new FormData(e.currentTarget).get("name");
    try {
      await apiFetch("/brands", { method: "POST", body: JSON.stringify({ name }) });
      await load();
    } catch (error) {
      toast.error(
        error instanceof ApiError && error.status === 403
          ? "רק בעלי עסק יכולים ליצור מותג"
          : "לא הצלחנו ליצור את המותג",
      );
    }
  }

  function addWord(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const word = newWord.trim();
    if (word && !words.includes(word)) setWords([...words, word]);
    setNewWord("");
  }

  async function save(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!profile) return;
    const form = new FormData(e.currentTarget);
    setSaving(true);
    try {
      const saved = await apiFetch<BrandProfile>(`/brands/${profile.id}/profile`, {
        method: "PUT",
        body: JSON.stringify({
          business_type: form.get("business_type") || null,
          tone: form.get("tone"),
          audience: form.get("audience") || null,
          banned_words: words,
        }),
      });
      setProfile(saved);
      setWords(saved.banned_words);
      toast.success("פרופיל המותג נשמר");
    } catch (error) {
      toast.error(
        error instanceof ApiError && error.status === 403
          ? "רק בעל/ת המותג יכולים לערוך"
          : "לא הצלחנו לשמור, נסו שוב",
      );
    } finally {
      setSaving(false);
    }
  }

  if (profile === undefined) return <p className="text-muted-foreground">טוען...</p>;

  if (profile === null) {
    return (
      <form onSubmit={createBrand} className="flex max-w-md flex-col gap-4">
        <h1 className="text-3xl font-bold">יצירת מותג</h1>
        <p className="text-muted-foreground">עוד אין לכם מותג. איך קוראים לעסק?</p>
        <Label htmlFor="name">שם המותג</Label>
        <Input id="name" name="name" maxLength={100} className="h-11" required />
        <Button type="submit" className="h-11">
          יצירת מותג
        </Button>
      </form>
    );
  }

  const readOnly = !profile.can_edit;

  return (
    <form key={profile.id} onSubmit={save} className="flex max-w-2xl flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-3xl font-bold">פרופיל המותג</h1>
        <p className="text-muted-foreground">{profile.name}</p>
      </div>

      {readOnly && (
        <p
          className="flex items-center gap-2 rounded-xl bg-muted p-3 text-sm"
          title="ההגדרות קובעות איך כל התוכן של המותג נכתב, ולכן רק הבעלים משנים אותן"
        >
          <Lock className="size-4" />
          רק בעל/ת המותג יכולים לערוך את ההגדרות. אפשר לצפות בהן.
        </p>
      )}

      <div className="flex flex-col gap-2">
        <Label htmlFor="business_type">סוג העסק</Label>
        <Input
          id="business_type"
          name="business_type"
          maxLength={100}
          placeholder="למשל: מאפייה שכונתית"
          defaultValue={profile.business_type ?? ""}
          disabled={readOnly}
          className="h-11"
        />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="tone">טון הדיבור</Label>
        <Textarea
          id="tone"
          name="tone"
          placeholder="למשל: חם, משפחתי, עם הומור קליל"
          defaultValue={profile.tone ?? ""}
          disabled={readOnly}
          required
        />
      </div>
      <div className="flex flex-col gap-2">
        <Label htmlFor="audience">קהל היעד</Label>
        <Textarea
          id="audience"
          name="audience"
          placeholder="למשל: משפחות צעירות בשכונה"
          defaultValue={profile.audience ?? ""}
          disabled={readOnly}
        />
      </div>

      <div className="flex flex-col gap-2">
        <Label htmlFor="new_word">מילים אסורות</Label>
        <div className="flex flex-wrap gap-2">
          {words.map((word) => (
            <span key={word} className="flex items-center gap-1 rounded-full bg-primary/10 px-3 py-1 text-sm">
              {word}
              {!readOnly && (
                <button
                  type="button"
                  aria-label={`הסרת ${word}`}
                  onClick={() => setWords(words.filter((w) => w !== word))}
                >
                  <X className="size-3" />
                </button>
              )}
            </span>
          ))}
          {words.length === 0 && <span className="text-sm text-muted-foreground">אין מילים אסורות</span>}
        </div>
        {!readOnly && (
          <Input
            id="new_word"
            value={newWord}
            onChange={(e) => setNewWord(e.target.value)}
            onKeyDown={addWord}
            maxLength={100}
            placeholder="כותבים מילה ולוחצים Enter"
            className="h-11"
          />
        )}
      </div>

      {!readOnly && (
        <Button type="submit" className="h-11 self-start px-8" disabled={saving}>
          שמירה
        </Button>
      )}
    </form>
  );
}
