import { createValidationError, type ValidationError } from "./report.js";

type UnsafeKind = "email" | "phone" | "crm_id" | "payment" | "raw_transcript";

const unsafePatterns: Array<{ kind: UnsafeKind; pattern: RegExp; fix: string }> = [
  {
    kind: "email",
    pattern: /\b[A-Z0-9._%+-]{1,64}@[A-Z0-9.-]{1,190}\.[A-Z]{2,24}\b/i,
    fix: "Replace email-like values with sanitized source summary IDs."
  },
  {
    kind: "phone",
    pattern: /(?<![\p{L}\p{N}])(?=(?:[+()\s./-]*\d){10,15}[+()\s./-]*(?!\d))[+()]?\d[\d\s()./-]*\d(?![\p{L}\p{N}])/u,
    fix: "Replace phone-like values with sanitized source summary IDs."
  },
  {
    kind: "crm_id",
    pattern: /\b(?:crm|lead|contact)[_-]?[0-9a-z]{6,64}\b/i,
    fix: "Replace CRM identifiers with opaque sanitized references."
  },
  {
    kind: "payment",
    pattern: /\b(?:\d[ -]?){13,19}\b/,
    fix: "Remove payment-adjacent values from the skill folder."
  },
  {
    kind: "raw_transcript",
    pattern: /\b(raw transcript|verbatim transcript|call recording)\b/i,
    fix: "Summarize source evidence without raw transcript excerpts."
  }
];

export function scanTextForUnsafeCustomerData(file: string, text: string): ValidationError[] {
  const errors: ValidationError[] = [];

  for (const { kind, pattern, fix } of unsafePatterns) {
    if (!pattern.test(text)) {
      continue;
    }
    errors.push(
      createValidationError({
        error_code: "UnsafeCustomerData",
        check_id: "pii_scan",
        file,
        problem: `Unsafe customer data pattern detected: ${kind}.`,
        why: "The five-file folder must not contain raw student identifiers, raw transcripts, CRM IDs, payment-like values, email-like values, or phone-like values.",
        fix,
        docs_url: "docs/validator.md#unsafecustomerdata",
        blocking: true
      })
    );
  }

  return errors;
}
