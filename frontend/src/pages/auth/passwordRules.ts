import { z } from "zod";

/** Mirrors the backend password policy so users see problems before submitting. */
export const passwordSchema = z.string()
  .min(8, "Use at least 8 characters")
  .max(128, "Use at most 128 characters")
  .regex(/[A-Za-z]/, "Add at least one letter")
  .regex(/\d/, "Add at least one number");
