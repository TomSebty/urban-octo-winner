/** Matches backend PostFormat and shapes in app/schemas/post_formats.py */

export type PostFormat = "text" | "carousel" | "image" | "reel";

export type PostBody = {
  hook?: string;
  body?: string;
  cta?: string;
  image_prompt?: string;
  caption?: string;
  slides?: { headline: string; text: string }[];
  scenes?: string[];
};

export const FORMAT_LABELS: Record<PostFormat, string> = {
  text: "טקסט",
  carousel: "קרוסלה",
  image: "תמונה",
  reel: "ריל",
};

export type CriticWarning = { word: string; field: string };