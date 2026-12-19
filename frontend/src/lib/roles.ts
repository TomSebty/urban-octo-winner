export type Role = "owner" | "creator" | "admin";

export const ROLE_LABELS: Record<Role, string> = {
  owner: "בעל/ת עסק",
  creator: "יוצר/ת תוכן",
  admin: "מנהל/ת מערכת",
};
