export const submitBlockerCodes = [
  "MissingSavedDraft",
  "ValidationFailed",
  "MissingScenarioCoverage",
  "MappingAmbiguous",
  "MappingUnmapped",
  "StaleContentHash",
  "UnsafeSourceSummary",
  "UnknownReference",
  "WrongRole",
  "WrongState"
] as const;

export type SubmitBlockerCode = (typeof submitBlockerCodes)[number];
