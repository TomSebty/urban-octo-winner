import type { PostBody, PostFormat } from "@/lib/post-formats";
import { FORMAT_LABELS } from "@/lib/post-formats";

type Props = {
  format: PostFormat;
  body: PostBody;
  /** When false, skip the format pill (e.g. on the new-post screen where format is already chosen). */
  showFormat?: boolean;
};

export function PostPreview({ format, body, showFormat = true }: Props) {
  return (
    <article className="flex flex-col gap-3 rounded-2xl border bg-card p-6">
      {showFormat && (
        <span className="w-fit rounded-full bg-muted px-3 py-1 text-xs font-medium">{FORMAT_LABELS[format]}</span>
      )}
      {format === "text" && (
        <>
          <p className="text-lg font-bold">{body.hook}</p>
          <p className="whitespace-pre-line">{body.body}</p>
          {body.cta && <p className="font-semibold text-primary">{body.cta}</p>}
        </>
      )}
      {format === "carousel" && (
        <>
          <p className="text-lg font-bold">{body.hook}</p>
          <ol className="flex list-decimal flex-col gap-3 ps-5">
            {body.slides?.map((slide, i) => (
              <li key={i}>
                <p className="font-semibold">{slide.headline}</p>
                <p className="whitespace-pre-line text-sm text-muted-foreground">{slide.text}</p>
              </li>
            ))}
          </ol>
          {body.cta && <p className="font-semibold text-primary">{body.cta}</p>}
        </>
      )}
      {format === "image" && (
        <>
          <p className="text-sm text-muted-foreground">
            <span className="font-medium text-foreground">פרומפט לתמונה: </span>
            {body.image_prompt}
          </p>
          <p className="whitespace-pre-line">{body.caption}</p>
          {body.cta && <p className="font-semibold text-primary">{body.cta}</p>}
        </>
      )}
      {format === "reel" && (
        <>
          <p className="text-lg font-bold">{body.hook}</p>
          <ol className="flex list-decimal flex-col gap-2 ps-5 text-sm">
            {body.scenes?.map((scene, i) => (
              <li key={i}>{scene}</li>
            ))}
          </ol>
          <p className="whitespace-pre-line">{body.caption}</p>
          {body.cta && <p className="font-semibold text-primary">{body.cta}</p>}
        </>
      )}
    </article>
  );
}