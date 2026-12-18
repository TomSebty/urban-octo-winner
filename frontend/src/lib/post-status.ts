export type PostStatus = "draft" | "pending" | "approved" | "rejected";

export const STATUS_LABELS: Record<PostStatus, string> = {
  draft: "טיוטה",
  pending: "ממתין לאישור",
  approved: "מאושר",
  rejected: "נדחה",
};
