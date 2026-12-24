"use client";

import { useEffect, useState, type KeyboardEvent, type SubmitEvent } from "react";
import { Lock, X } from "lucide-react";
import { toast } from "sonner";
import { PastPostsUpload } from "@/components/past-posts-upload";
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
  const [isCreator, setIsCreator] = useState(false);

  async function load() {
    try {
      const brands = await apiFetch<BrandSummary[]>("/brands");
      if (brands.length === 0) {
        const me = await apiFetch<{ role: string }>("/auth/me");
        setIsCreator(me.role === "creator");
        return setProfile(null);
      }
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

  if (profile === null && isCreator) {
    return (
      <div className="flex max-w-md flex-col gap-2">
        <h1 className="text-3xl font-bold">עוד לא שויכת למותג</h1>
        <p className="text-muted-foreground">
          בקשו מבעל/ת המותג להוסיף אתכם לצוות, עם האימייל שנרשמתם בו. אחרי זה המותג יופיע כאן.
        </p>
      </div>
    );
  }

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
    <div className="flex max-w-2xl flex-col gap-10">
    <form key={profile.id} onSubmit={save} className="flex flex-col gap-6">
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
    {!readOnly && <PastPostsUpload brandId={profile.id} />}
    {!readOnly && <TeamSection brandId={profile.id} />}
    </div>
  );
}

type Member = { user_id: number; email: string };

/** The owner adds content creators to the brand by the email they signed up with. */
function TeamSection({ brandId }: { brandId: number }) {
  const [members, setMembers] = useState<Member[]>([]);
  const url = `/brands/${brandId}/members`;

  useEffect(() => {
    apiFetch<Member[]>(url)
      .then(setMembers)
      .catch(() => toast.error("לא הצלחנו לטעון את הצוות"));
  }, [url]);

  async function add(e: SubmitEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const email = new FormData(form).get("email");
    try {
      const added = await apiFetch<Member>(url, { method: "POST", body: JSON.stringify({ email }) });
      setMembers((list) => (list.some((m) => m.user_id === added.user_id) ? list : [...list, added]));
      form.reset();
      toast.success("נוסף/ה לצוות");
    } catch (error) {
      toast.error(
        error instanceof ApiError && error.status === 404
          ? "לא מצאנו יוצר/ת תוכן רשום/ה עם האימייל הזה"
          : "לא הצלחנו להוסיף, נסו שוב",
      );
    }
  }

  async function remove(member: Member) {
    try {
      await apiFetch(`${url}/${member.user_id}`, { method: "DELETE" });
      setMembers((list) => list.filter((m) => m.user_id !== member.user_id));
    } catch {
      toast.error("לא הצלחנו להסיר, נסו שוב");
    }
  }

  return (
    <section className="flex flex-col gap-4 border-t pt-8">
      <div className="flex flex-col gap-1">
        <h2 className="text-2xl font-bold">הצוות</h2>
        <p className="text-muted-foreground">יוצרי תוכן בצוות יכולים ליצור פוסטים למותג ולצפות בהגדרות.</p>
      </div>
      <ul className="flex flex-col gap-2">
        {members.map((member) => (
          <li key={member.user_id} className="flex items-center justify-between rounded-xl border p-3">
            <span dir="ltr">{member.email}</span>
            <Button type="button" variant="ghost" size="sm" onClick={() => remove(member)}>
              הסרה
            </Button>
          </li>
        ))}
        {members.length === 0 && <li className="text-sm text-muted-foreground">עוד אין יוצרי תוכן בצוות</li>}
      </ul>
      <form onSubmit={add} className="flex gap-2">
        <Label htmlFor="member_email" className="sr-only">
          אימייל של יוצר/ת התוכן
        </Label>
        <Input
          id="member_email"
          name="email"
          type="email"
          dir="ltr"
          placeholder="creator@example.com"
          className="h-11"
          required
        />
        <Button type="submit" className="h-11">
          הוספה לצוות
        </Button>
      </form>
    </section>
  );
}
