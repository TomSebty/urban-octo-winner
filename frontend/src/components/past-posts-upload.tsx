"use client";

import { useId, useState, type ChangeEvent, type DragEvent } from "react";
import { CircleCheck, FileUp, Info, TriangleAlert } from "lucide-react";
import { toast } from "sonner";
import { ApiError, apiFetch } from "@/lib/api";

// Why a row of the file was not saved (the server's codes).
type IssueCode = "empty_text" | "too_long" | "extra_cells" | "duplicate" | "already_uploaded";

type UploadReport = {
  file_format: "csv" | "xlsx";
  total_rows: number;
  inserted: number;
  skipped: Record<IssueCode, number>;
  issues: { row_number: number; code: IssueCode; message: string; blocking: boolean }[];
  issues_truncated: boolean;
  // Strict mode only (this screen never asks for it): nothing was saved.
  rejected: boolean;
};

// Same limits as the backend. The server checks again; these only give a faster answer.
const MAX_FILE_BYTES = 5 * 1024 * 1024;
const ACCEPTED_EXTENSIONS = [".csv", ".xlsx"];

const ISSUE_CODES: IssueCode[] = ["empty_text", "too_long", "extra_cells", "duplicate", "already_uploaded"];

// Short labels for the counts under the summary.
const SKIPPED_LABELS: Record<IssueCode, string> = {
  empty_text: "בלי טקסט",
  too_long: "ארוך מדי",
  extra_cells: "תאים עודפים בשורה",
  duplicate: "כפול בקובץ",
  already_uploaded: "כבר הועלה בעבר",
};

// Full reasons for the row-by-row table.
const ISSUE_LABELS: Record<IssueCode, string> = {
  empty_text: "תא הטקסט ריק",
  too_long: "הפוסט ארוך מ־5,000 תווים",
  // A CSV row with more cells than the header has columns: a comma split the text.
  extra_cells: "בשורה יש יותר תאים מעמודות. אם יש פסיק בטקסט, שימו את הטקסט בין מרכאות",
  duplicate: "אותו פוסט מופיע בשורה קודמת בקובץ",
  already_uploaded: "הפוסט כבר הועלה בעבר",
};

// Why the whole file was refused (the server's codes). The server's English messages are never shown.
// Each sentence ends with a Hebrew word: after "5MB" the final period would be drawn as ".5MB".
const FILE_ERRORS: Record<string, string> = {
  empty_file: "הקובץ ריק.",
  unsupported_format: "אפשר להעלות רק קובץ CSV או קובץ Excel (xlsx). בחרו קובץ אחר.",
  invalid_xlsx: "לא הצלחנו לפתוח את קובץ ה־Excel. שמרו אותו מחדש כ־xlsx ונסו שוב.",
  invalid_csv: "קובץ ה־CSV לא תקין. שמרו אותו מחדש ונסו שוב.",
  bad_encoding: "לא הצלחנו לקרוא את הטקסט בקובץ. שמרו אותו כ־CSV UTF-8 ונסו שוב.",
  missing_text_column: "בקובץ חסרה עמודה בשם text. כתבו text בשורת הכותרת, מעל עמודת הפוסטים, ונסו שוב.",
  no_rows: "בקובץ יש שורת כותרת, אבל אין בו פוסטים.",
  too_many_rows: "בקובץ יש יותר מ־5,000 פוסטים. חלקו אותו לכמה קבצים והעלו אותם אחד אחד.",
  too_many_empty_rows: "בקובץ יש אלפי שורות ריקות. מחקו אותן, או העתיקו את הפוסטים לקובץ חדש, ונסו שוב.",
  // An Excel file that is too heavy to read safely. docs/INGEST.md lists the limits.
  xlsx_too_complex: "קובץ ה־Excel גדול או מורכב מדי. העתיקו את הפוסטים לקובץ Excel חדש, או שמרו את הגיליון כ־CSV, ונסו שוב.",
  file_too_large: "הקובץ גדול מדי. אפשר להעלות עד 5MB בכל קובץ.",
};

// The drop zone's classes that do not depend on its state.
// Its children ignore the pointer, so dragging over them does not fire dragleave on the zone itself.
const DROP_ZONE =
  "flex min-h-44 flex-col items-center justify-center gap-3 rounded-2xl border border-dashed p-8 text-center " +
  "transition-colors *:pointer-events-none " +
  "has-[:focus-visible]:border-ring has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-ring/50";

// A third of the track that slides from one end to the other and back, for as long as the upload runs.
const MOVING_BAR =
  "block h-full w-1/3 rounded-full bg-primary animate-in slide-in-from-left-[200%] " +
  "duration-1000 ease-in-out direction-alternate repeat-infinite";

const ONE_FILE_ONLY = "אפשר להעלות קובץ אחד בכל פעם.";

function formatNumber(value: number): string {
  return value.toLocaleString("he-IL");
}

/** A problem we can see before sending the file, or null when it looks fine. */
function checkBeforeUpload(file: File): string | null {
  const name = file.name.toLowerCase();
  if (!ACCEPTED_EXTENSIONS.some((extension) => name.endsWith(extension))) return FILE_ERRORS.unsupported_format;
  if (file.size > MAX_FILE_BYTES) return FILE_ERRORS.file_too_large;
  if (file.size === 0) return FILE_ERRORS.empty_file;
  return null;
}

function uploadErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    // A proxy in front of the API may answer 413 without our JSON body.
    if (error.status === 413) return FILE_ERRORS.file_too_large;
    if (error.code !== undefined && Object.hasOwn(FILE_ERRORS, error.code)) return FILE_ERRORS[error.code];
    if (error.status === 403) return "רק בעל/ת המותג יכולים להעלות פוסטים.";
    if (error.status === 404) return "המותג לא נמצא. רעננו את הדף ונסו שוב.";
  }
  return "לא הצלחנו להעלות את הקובץ, נסו שוב.";
}

/** True when the file had nothing new: every row is a post the brand already uploaded. */
function isRepeatUpload(report: UploadReport): boolean {
  return report.total_rows > 0 && report.skipped.already_uploaded === report.total_rows;
}

function summaryTitle(report: UploadReport): string {
  const total = formatNumber(report.total_rows);
  if (report.rejected) return "הקובץ לא נשמר, כי יש בו שורות שצריך לתקן";
  if (isRepeatUpload(report)) return "כל הפוסטים שבקובץ כבר הועלו בעבר";
  if (report.inserted === 0) return "לא נשמרו פוסטים מהקובץ";
  if (report.inserted === report.total_rows) {
    return report.inserted === 1 ? "הפוסט שבקובץ נשמר" : `כל ${total} הפוסטים שבקובץ נשמרו`;
  }
  return report.inserted === 1
    ? `נשמר פוסט אחד מתוך ${total} הפוסטים שבקובץ`
    : `נשמרו ${formatNumber(report.inserted)} מתוך ${total} הפוסטים שבקובץ`;
}

/** The owner uploads a file of posts the brand already published, so the AI can learn its voice (#49). */
export function PastPostsUpload({ brandId }: { brandId: number }) {
  const inputId = useId();
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  // The last file the owner chose: shown while it uploads and next to its result or error.
  const [fileName, setFileName] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<UploadReport | null>(null);

  async function upload(file: File) {
    setFileName(file.name);
    setReport(null);
    const problem = checkBeforeUpload(file);
    setError(problem);
    if (problem) return;

    const body = new FormData();
    body.append("file", file);
    setUploading(true);
    try {
      const result = await apiFetch<UploadReport>(`/brands/${brandId}/ingest/csv`, { method: "POST", body });
      setReport(result);
      if (result.inserted > 0) toast.success(result.inserted === 1 ? "הפוסט נשמר" : "הפוסטים נשמרו");
    } catch (err) {
      setError(uploadErrorMessage(err));
    } finally {
      setUploading(false);
    }
  }

  function chooseFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    // Clear the input, so choosing the same file again still fires this event.
    e.target.value = "";
    if (file) upload(file);
  }

  function dragOver(e: DragEvent<HTMLLabelElement>) {
    // Without preventDefault the browser refuses the drop and opens the file instead.
    e.preventDefault();
    e.dataTransfer.dropEffect = uploading ? "none" : "copy";
    if (!uploading && e.dataTransfer.types.includes("Files")) setDragging(true);
  }

  function drop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragging(false);
    if (uploading) return;
    const files = e.dataTransfer.files;
    if (files.length > 1) {
      setFileName(null);
      setReport(null);
      setError(ONE_FILE_ONLY);
    } else if (files.length === 1) {
      upload(files[0]);
    }
  }

  const repeatUpload = report !== null && isRepeatUpload(report);
  const skippedTotal = report ? ISSUE_CODES.reduce((sum, code) => sum + (report.skipped[code] ?? 0), 0) : 0;

  return (
    <section className="flex flex-col gap-4 border-t pt-8">
      <div className="flex flex-col gap-1">
        <h2 className="text-2xl font-bold">פוסטים קודמים</h2>
        <p className="text-muted-foreground">
          העלו קובץ עם פוסטים שהמותג כבר פרסם, כדי שה־AI יכיר את הסגנון שלכם.
        </p>
      </div>

      <label
        htmlFor={inputId}
        onDragOver={dragOver}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
        className={`${DROP_ZONE} ${
          uploading
            ? "cursor-progress bg-muted/50"
            : dragging
              ? "border-primary bg-primary/10"
              : "cursor-pointer bg-card hover:border-primary"
        }`}
      >
        {/* Visually hidden but still focusable, so the keyboard opens the file picker too. */}
        <input
          id={inputId}
          type="file"
          accept={ACCEPTED_EXTENSIONS.join(",")}
          onChange={chooseFile}
          disabled={uploading}
          className="sr-only"
        />
        <FileUp className={`size-10 ${uploading || dragging ? "text-primary" : "text-muted-foreground"}`} />
        {uploading ? (
          <>
            <span className="max-w-full font-semibold break-all">
              מעלים את <span dir="ltr">{fileName}</span>...
            </span>
            {/* No percentage (the upload is one short request): a bar that moves from side to side. */}
            <span
              role="progressbar"
              aria-label="העלאת הקובץ"
              className="h-1.5 w-48 overflow-hidden rounded-full bg-primary/15"
            >
              <span className={MOVING_BAR} />
            </span>
          </>
        ) : (
          <>
            <span className="font-semibold">
              {dragging ? "שחררו כאן את הקובץ" : "גררו לכאן קובץ, או לחצו כדי לבחור"}
            </span>
            <span className="text-sm text-muted-foreground">
              קובץ CSV או Excel (xlsx) עם עמודה בשם{" "}
              <code dir="ltr" className="rounded bg-muted px-1.5 py-0.5 font-mono">
                text
              </code>{" "}
              שבה פוסט אחד בכל שורה. עד 5MB ועד 5,000 פוסטים בקובץ.
            </span>
          </>
        )}
      </label>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-2xl border border-destructive/40 bg-destructive/5 p-4"
        >
          <TriangleAlert className="mt-0.5 size-5 shrink-0 text-destructive" />
          <div className="flex min-w-0 flex-col gap-1">
            {fileName && (
              <span dir="ltr" className="max-w-full self-start truncate text-sm text-muted-foreground">
                {fileName}
              </span>
            )}
            <p className="font-medium text-destructive">{error}</p>
          </div>
        </div>
      )}

      {report && (
        <div role="status" className="flex flex-col gap-4 rounded-2xl border bg-card p-6">
          <div className="flex items-start gap-3">
            {report.inserted > 0 ? (
              <CircleCheck className="mt-1 size-5 shrink-0 text-primary" />
            ) : (
              <Info className="mt-1 size-5 shrink-0 text-muted-foreground" />
            )}
            <div className="flex min-w-0 flex-col gap-1">
              <p className="text-lg font-bold">{summaryTitle(report)}</p>
              {fileName && (
                <span dir="ltr" className="max-w-full self-start truncate text-sm text-muted-foreground">
                  {fileName}
                </span>
              )}
            </div>
          </div>

          {repeatUpload && (
            <p className="text-sm text-muted-foreground">אין בקובץ פוסטים חדשים, אז לא נוסף שום דבר.</p>
          )}

          {/* A repeat upload needs no details: the title already says why nothing was saved. */}
          {!repeatUpload && skippedTotal > 0 && (
            <div className="flex flex-col gap-2">
              <p className="text-sm text-muted-foreground">
                {report.rejected
                  ? "מה שצריך לתקן:"
                  : skippedTotal === 1
                    ? "שורה אחת לא נשמרה:"
                    : `${formatNumber(skippedTotal)} שורות לא נשמרו:`}
              </p>
              <ul className="flex flex-wrap gap-2 text-sm">
                {ISSUE_CODES.filter((code) => report.skipped[code] > 0).map((code) => (
                  <li key={code} className="rounded-full bg-muted px-3 py-1">
                    {SKIPPED_LABELS[code]}: <span className="font-semibold">{formatNumber(report.skipped[code])}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {!repeatUpload && report.issues.length > 0 && (
            <div className="max-h-72 overflow-y-auto rounded-xl border">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-muted text-muted-foreground">
                  <tr>
                    <th className="w-28 p-3 text-start font-medium">שורה בקובץ</th>
                    <th className="p-3 text-start font-medium">למה לא נשמרה</th>
                  </tr>
                </thead>
                <tbody>
                  {report.issues.map((issue) => (
                    <tr key={`${issue.row_number}-${issue.code}`} className="border-t">
                      <td className="p-3">{issue.row_number}</td>
                      <td className="p-3">{ISSUE_LABELS[issue.code] ?? "השורה לא נשמרה"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {!repeatUpload && report.issues_truncated && (
            <p className="text-sm text-muted-foreground">
              מוצגות רק {formatNumber(report.issues.length)} השורות הראשונות שלא נשמרו.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
