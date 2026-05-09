import { ZodError } from "zod";
import { type CheckId, type ErrorCode, checkIds } from "./errors.js";
import { sha256ApprovalSelfHash, sha256NormalizedText } from "./hash.js";
import { inspectLeadQualificationFolder, readRequiredFileSafely, requiredFolderFiles, type RequiredFolderFile } from "./path-boundary.js";
import { scanTextForUnsafeCustomerData } from "./pii.js";
import { buildValidationReport, createValidationError, type ValidationCheck, type ValidationError, type ValidationReport } from "./report.js";
import {
  collectContractIds,
  findDuplicateIds,
  parseScenarioSet,
  parseSkillContract,
  scenarioClassTags,
  type ContractIds,
  type ScenarioClassTag,
  type ScenarioSet,
  type SkillContract
} from "./schemas.js";

const scenarioClassMinimums = {
  clear_complete: 2,
  vague_university: 2,
  misspelled_university: 1,
  campus_ambiguity: 1,
  multiple_universities: 1,
  unknown_university: 1,
  missing_room_type: 2,
  room_type_synonym: 1,
  missing_budget: 1,
  invalid_budget: 2,
  third_party_contact: 1,
  non_english_or_accented: 1,
  abandoned_flow: 1,
  duplicate_lead: 2,
  conflicting_facts_across_turns: 2,
  human_fallback: 2
} satisfies Record<ScenarioClassTag, number>;

const requiredParityClasses = new Set<ScenarioClassTag>([
  "vague_university",
  "missing_room_type",
  "invalid_budget",
  "duplicate_lead",
  "conflicting_facts_across_turns",
  "human_fallback"
]);

type RequiredFileTexts = Record<RequiredFolderFile, string>;
type RequiredFilePaths = Record<RequiredFolderFile, string>;
type MutableCheckSet = Set<CheckId>;

type ValidationInput = {
  folderPath: string;
  files: RequiredFilePaths;
};

type JsonOrSchemaResult<T> = { ok: true; value: T } | { ok: false; errors: ValidationError[] };

const safeIdPattern = /^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/;
const allowedApprovalStates = new Set(["draft"]);
const blockedApprovalStates = new Set([
  "approved_with_changes",
  "blocked",
  "changes_requested",
  "insufficient_evidence",
  "needs_changes",
  "rejected"
]);

const inspectionFailureSkippedChecks: CheckId[] = [
  "required_files",
  "allowed_files",
  "file_size",
  "json_parse",
  "contract_schema",
  "scenario_schema",
  "canonical_references",
  "scenario_matrix",
  "parity_pairs",
  "pii_scan",
  "content_lock",
  "approval_state"
];

const downstreamValidationChecks: CheckId[] = [
  "json_parse",
  "contract_schema",
  "scenario_schema",
  "canonical_references",
  "scenario_matrix",
  "parity_pairs",
  "pii_scan",
  "content_lock",
  "approval_state"
];

export async function validateLeadQualificationFolder(folderArg: string | undefined): Promise<ValidationReport> {
  const inspection = await inspectLeadQualificationFolder(folderArg);
  if (!inspection.ok) {
    return buildValidationReport({
      folderPath: inspection.folderPath,
      errors: inspection.errors,
      checks: validationChecks(inspection.errors, inspectionFailureSkippedChecks)
    });
  }

  const input = { folderPath: inspection.folderPath, files: inspection.files };
  const readResult = await readRequiredFiles(input);
  if (!readResult.ok) {
    return buildValidationReport({
      folderPath: input.folderPath,
      errors: readResult.errors,
      checks: validationChecks(readResult.errors, downstreamValidationChecks)
    });
  }

  const skippedChecks: MutableCheckSet = new Set();
  const errors: ValidationError[] = scanFilesForUnsafeCustomerData(readResult.texts);
  const contractResult = jsonOrSchemaError({
    file: "skill_contract.json",
    text: readResult.texts["skill_contract.json"],
    schemaErrorCode: "InvalidSkillContract",
    parse: parseSkillContract
  });
  const scenariosResult = jsonOrSchemaError({
    file: "scenarios.json",
    text: readResult.texts["scenarios.json"],
    schemaErrorCode: "InvalidScenarios",
    parse: parseScenarioSet
  });

  if (!contractResult.ok) {
    errors.push(...contractResult.errors);
    if (hasErrorCode(contractResult.errors, "MalformedJson")) {
      skippedChecks.add("contract_schema");
    }
    skippedChecks.add("canonical_references");
    skippedChecks.add("scenario_matrix");
    skippedChecks.add("parity_pairs");
  }
  if (!scenariosResult.ok) {
    errors.push(...scenariosResult.errors);
    if (hasErrorCode(scenariosResult.errors, "MalformedJson")) {
      skippedChecks.add("scenario_schema");
    }
    skippedChecks.add("canonical_references");
    skippedChecks.add("scenario_matrix");
    skippedChecks.add("parity_pairs");
  }

  if (contractResult.ok) {
    errors.push(...validateDuplicateCanonicalIds(contractResult.value));
  }
  if (scenariosResult.ok) {
    errors.push(...validateDuplicateScenarioIds(scenariosResult.value));
  }
  if (contractResult.ok && scenariosResult.ok) {
    errors.push(
      ...validateCanonicalReferences(contractResult.value, scenariosResult.value, readResult.texts["current_flow_audit.md"]),
      ...validateScenarioMatrix(scenariosResult.value),
      ...validateParityPairs(scenariosResult.value)
    );
  }
  errors.push(...validateContentLock(readResult.texts));
  errors.push(...validateApprovalState(readResult.texts["approval.md"]));

  return buildValidationReport({
    folderPath: input.folderPath,
    errors,
    checks: validationChecks(errors, [...skippedChecks])
  });
}

function hasErrorCode(errors: readonly ValidationError[], errorCode: ErrorCode): boolean {
  return errors.some((error) => error.error_code === errorCode);
}

async function readRequiredFiles(input: ValidationInput): Promise<{ ok: true; texts: RequiredFileTexts } | { ok: false; errors: ValidationError[] }> {
  const texts = {} as RequiredFileTexts;
  const errors: ValidationError[] = [];

  await Promise.all(
    requiredFolderFiles.map(async (file) => {
      const result = await readRequiredFileSafely(file, input.files[file]);
      if (result.ok) {
        texts[file] = result.text;
      } else {
        errors.push(result.error);
      }
    })
  );

  if (errors.length > 0) {
    return { ok: false, errors };
  }
  return { ok: true, texts };
}

function scanFilesForUnsafeCustomerData(texts: RequiredFileTexts): ValidationError[] {
  return requiredFolderFiles.flatMap((file) => {
    const text = file === "approval.md" ? texts[file].replace(/sha256:[a-f0-9]{64}/g, "sha256:<content-lock-hash>") : texts[file];
    return scanTextForUnsafeCustomerData(file, text);
  });
}

function jsonOrSchemaError<T>(input: {
  file: RequiredFolderFile;
  text: string;
  schemaErrorCode: Extract<ErrorCode, "InvalidSkillContract" | "InvalidScenarios">;
  parse: (value: unknown) => T;
}): JsonOrSchemaResult<T> {
  let parsedJson: unknown;
  try {
    parsedJson = JSON.parse(input.text);
  } catch {
    return {
      ok: false,
      errors: [
        createValidationError({
          error_code: "MalformedJson",
          check_id: "json_parse",
          file: input.file,
          problem: "JSON file is malformed.",
          why: "The validator could not parse this file as JSON.",
          fix: "Fix JSON syntax, then run validation again.",
          docs_url: "docs/validator.md#malformedjson",
          blocking: true
        })
      ]
    };
  }

  try {
    return { ok: true, value: input.parse(parsedJson) };
  } catch (error) {
    if (error instanceof ZodError) {
      return {
        ok: false,
        errors: [
          createValidationError({
            error_code: input.schemaErrorCode,
            check_id: input.schemaErrorCode === "InvalidSkillContract" ? "contract_schema" : "scenario_schema",
            file: input.file,
            path: firstZodPath(error),
            problem: "JSON file does not match the required schema.",
            why: "The validator accepts only the locked v0.1 schema shape.",
            fix: "Update the file to match the v0.1 schema.",
            docs_url: `docs/validator.md#${input.schemaErrorCode.toLowerCase()}`,
            blocking: true
          })
        ]
      };
    }

    return {
      ok: false,
      errors: [
        createValidationError({
          error_code: "InternalValidationError",
          check_id: "report_contract",
          file: input.file,
          problem: "Unexpected parser failure.",
          why: "The validator hit an unexpected error while parsing a JSON file.",
          fix: "Run validation again; if this persists, inspect the validator implementation.",
          docs_url: "docs/validator.md#internalvalidationerror",
          blocking: true
        })
      ]
    };
  }
}

function firstZodPath(error: ZodError): string {
  const issue = error.issues[0];
  if (!issue || issue.path.length === 0) {
    return "$";
  }
  return issue.path.map((part) => String(part)).join(".");
}

function validateDuplicateCanonicalIds(contract: SkillContract): ValidationError[] {
  const registries: Array<{ path: string; items: readonly { id: string }[] }> = [
    { path: "fields", items: contract.fields },
    { path: "universities", items: contract.universities },
    { path: "room_types", items: contract.room_types },
    { path: "budget_rules", items: contract.budget_rules },
    { path: "actions", items: contract.actions },
    { path: "handoffs", items: contract.handoffs },
    { path: "ambiguous_inputs", items: contract.ambiguous_inputs },
    { path: "measurement_labels", items: contract.measurement_labels }
  ];

  return registries.flatMap(({ path, items }) =>
    findDuplicateIds(items).map(() =>
      createValidationError({
        error_code: "DuplicateCanonicalId",
        check_id: "canonical_references",
        file: "skill_contract.json",
        path,
        problem: "Duplicate canonical ID is present in the skill contract.",
        why: "Canonical registries must resolve each ID to exactly one entry.",
        fix: "Remove or rename the duplicate ID in the registry.",
        docs_url: "docs/validator.md#duplicatecanonicalid",
        blocking: true
      })
    )
  );
}

function validateDuplicateScenarioIds(scenarioSet: ScenarioSet): ValidationError[] {
  return findDuplicateIds(scenarioSet.scenarios).map(() =>
    createValidationError({
      error_code: "DuplicateScenarioId",
      check_id: "scenario_schema",
      file: "scenarios.json",
      path: "scenarios",
      problem: "Duplicate scenario ID is present.",
      why: "Each sanitized scenario must have a stable unique ID.",
      fix: "Remove or rename the duplicate scenario ID.",
      docs_url: "docs/validator.md#duplicatescenarioid",
      blocking: true
    })
  );
}

function validateCanonicalReferences(contract: SkillContract, scenarioSet: ScenarioSet, auditText: string): ValidationError[] {
  const ids = collectContractIds(contract);
  const sourceSummaryIds = collectSourceSummaryIds(auditText);
  const errors: ValidationError[] = [];

  validateContractInternalReferences(contract, ids, errors);

  for (const [scenarioIndex, scenario] of scenarioSet.scenarios.entries()) {
    for (const [fieldIndex] of scenario.expected.field_ids.entries()) {
      pushUnknown(errors, ids.fields, scenario.expected.field_ids[fieldIndex], `scenarios[${scenarioIndex}].expected.field_ids[${fieldIndex}]`, "field");
    }
    pushOptionalUnknown(errors, ids.universities, scenario.expected.university_id, `scenarios[${scenarioIndex}].expected.university_id`, "university");
    pushOptionalUnknown(errors, ids.room_types, scenario.expected.room_type_id, `scenarios[${scenarioIndex}].expected.room_type_id`, "room type");
    pushOptionalUnknown(errors, ids.budget_rules, scenario.expected.budget_rule_id, `scenarios[${scenarioIndex}].expected.budget_rule_id`, "budget rule");
    pushOptionalUnknown(errors, ids.handoffs, scenario.expected.handoff_id, `scenarios[${scenarioIndex}].expected.handoff_id`, "handoff");
    pushOptionalUnknown(errors, ids.ambiguous_inputs, scenario.expected.ambiguous_input_id, `scenarios[${scenarioIndex}].expected.ambiguous_input_id`, "ambiguous input");
    pushUnknown(errors, ids.actions, scenario.expected.action_id, `scenarios[${scenarioIndex}].expected.action_id`, "action");

    for (const [labelIndex] of scenario.expected.measurement_label_ids.entries()) {
      pushUnknown(
        errors,
        ids.measurement_labels,
        scenario.expected.measurement_label_ids[labelIndex],
        `scenarios[${scenarioIndex}].expected.measurement_label_ids[${labelIndex}]`,
        "measurement label"
      );
    }

    for (const [sourceIndex, sourceSummaryId] of scenario.source_summary_ids.entries()) {
      if (!sourceSummaryIds.has(sourceSummaryId)) {
        errors.push(unknownReferenceError(`scenarios[${scenarioIndex}].source_summary_ids[${sourceIndex}]`, "source summary"));
      }
    }
  }

  return errors;
}

function collectSourceSummaryIds(auditText: string): Set<string> {
  const ids = new Set<string>();

  for (const line of auditText.split(/\r\n|\n|\r/)) {
    const cells = line.split("|").map((cell) => cell.trim());
    const firstColumn = cells[1];
    if (firstColumn && safeIdPattern.test(firstColumn)) {
      ids.add(firstColumn);
    }
  }

  return ids;
}

function validateContractInternalReferences(contract: SkillContract, ids: ContractIds, errors: ValidationError[]): void {
  for (const [index, ambiguousInput] of contract.ambiguous_inputs.entries()) {
    pushUnknown(
      errors,
      ids.actions,
      ambiguousInput.clarification_action_id,
      `ambiguous_inputs[${index}].clarification_action_id`,
      "clarification action",
      "skill_contract.json"
    );
  }
}

function pushOptionalUnknown(
  errors: ValidationError[],
  known: Set<string>,
  value: string | undefined,
  path: string,
  label: string,
  file: RequiredFolderFile = "scenarios.json"
): void {
  if (value) {
    pushUnknown(errors, known, value, path, label, file);
  }
}

function pushUnknown(
  errors: ValidationError[],
  known: Set<string>,
  value: string | undefined,
  path: string,
  label: string,
  file: RequiredFolderFile = "scenarios.json"
): void {
  if (!value || known.has(value)) {
    return;
  }
  errors.push(unknownReferenceError(path, label, file));
}

function unknownReferenceError(path: string, label: string, file: RequiredFolderFile = "scenarios.json"): ValidationError {
  return createValidationError({
    error_code: "UnknownCanonicalReference",
    check_id: "canonical_references",
    file,
    path,
    problem: `Unknown ${label} reference.`,
    why: "A reference points at an ID that is not defined in the approved canonical registries.",
    fix: "Add the referenced ID to the approved registry, or change the reference to an approved ID.",
    docs_url: "docs/validator.md#unknowncanonicalreference",
    blocking: true
  });
}

function validateScenarioMatrix(scenarioSet: ScenarioSet): ValidationError[] {
  const errors: ValidationError[] = [];

  for (const classTag of scenarioClassTags) {
    const actual = scenarioSet.scenarios.filter((scenario) => scenario.class_tags.includes(classTag)).length;
    if (actual >= scenarioClassMinimums[classTag]) {
      continue;
    }
    errors.push(
      createValidationError({
        error_code: "MissingScenarioClassCoverage",
        check_id: "scenario_matrix",
        file: "scenarios.json",
        path: `class_tags.${classTag}`,
        problem: "Scenario class is under-covered.",
        why: "The v0.1 matrix requires the planned minimum sanitized examples for every scenario class.",
        fix: "Add enough sanitized scenarios for this class tag.",
        docs_url: "docs/validator.md#missingscenarioclasscoverage",
        blocking: true
      })
    );
  }

  return errors;
}

function validateParityPairs(scenarioSet: ScenarioSet): ValidationError[] {
  const errors: ValidationError[] = [];
  const scenariosByParityGroup = new Map<string, ScenarioSet["scenarios"]>();

  for (const scenario of scenarioSet.scenarios) {
    if (!scenario.parity_group_id) {
      continue;
    }
    const group = scenariosByParityGroup.get(scenario.parity_group_id) ?? [];
    group.push(scenario);
    scenariosByParityGroup.set(scenario.parity_group_id, group);
  }

  for (const groupScenarios of scenariosByParityGroup.values()) {
    if (isMatchedChatVoicePair(groupScenarios)) {
      continue;
    }
    errors.push(
      createValidationError({
        error_code: "MissingParityPair",
        check_id: "parity_pairs",
        file: "scenarios.json",
        path: "parity_group_id",
        problem: "Parity group does not contain matching chat and voice behavior.",
        why: "Parity groups prove the same lead-qualification behavior across chat and voice.",
        fix: "Keep each parity group to one chat scenario and one voice scenario with the same class tags and expected outcome.",
        docs_url: "docs/validator.md#missingparitypair",
        blocking: true
      })
    );
  }

  for (const classTag of requiredParityClasses) {
    if (hasCompleteParityPairForClass(scenarioSet, classTag)) {
      continue;
    }
    errors.push(
      createValidationError({
        error_code: "MissingParityPair",
        check_id: "parity_pairs",
        file: "scenarios.json",
        path: `class_tags.${classTag}`,
        problem: "Required scenario class does not have a chat/voice parity pair.",
        why: "This class must have the same behavior represented once in chat and once in voice.",
        fix: "Add one chat and one voice scenario with the same parity group for this class.",
        docs_url: "docs/validator.md#missingparitypair",
        blocking: true
      })
    );
  }

  return errors;
}

function hasCompleteParityPairForClass(scenarioSet: ScenarioSet, classTag: ScenarioClassTag): boolean {
  const scenariosByParityGroup = new Map<string, ScenarioSet["scenarios"]>();

  for (const scenario of scenarioSet.scenarios) {
    if (!scenario.parity_group_id || !scenario.class_tags.includes(classTag)) {
      continue;
    }
    const group = scenariosByParityGroup.get(scenario.parity_group_id) ?? [];
    group.push(scenario);
    scenariosByParityGroup.set(scenario.parity_group_id, group);
  }

  return [...scenariosByParityGroup.values()].some((groupScenarios) => isMatchedChatVoicePair(groupScenarios));
}

function isChatVoicePair(scenarios: ScenarioSet["scenarios"]): boolean {
  return scenarios.length === 2 && scenarios.map((scenario) => scenario.channel).sort().join(",") === "chat,voice";
}

function isMatchedChatVoicePair(scenarios: ScenarioSet["scenarios"]): boolean {
  if (!isChatVoicePair(scenarios)) {
    return false;
  }

  const [firstScenario, secondScenario] = scenarios;
  if (!firstScenario || !secondScenario) {
    return false;
  }

  return parityBehaviorKey(firstScenario) === parityBehaviorKey(secondScenario);
}

function parityBehaviorKey(scenario: ScenarioSet["scenarios"][number]): string {
  return JSON.stringify({
    class_tags: [...scenario.class_tags].sort(),
    expected: {
      field_ids: [...scenario.expected.field_ids].sort(),
      university_id: scenario.expected.university_id ?? null,
      room_type_id: scenario.expected.room_type_id ?? null,
      budget_rule_id: scenario.expected.budget_rule_id ?? null,
      action_id: scenario.expected.action_id,
      handoff_id: scenario.expected.handoff_id ?? null,
      ambiguous_input_id: scenario.expected.ambiguous_input_id ?? null,
      measurement_label_ids: [...scenario.expected.measurement_label_ids].sort()
    }
  });
}

function validateContentLock(texts: RequiredFileTexts): ValidationError[] {
  const errors: ValidationError[] = [];
  const rows = parseContentLockRows(texts["approval.md"]);

  for (const file of requiredFolderFiles) {
    const expectedHash = rows.get(file);
    if (!expectedHash) {
      errors.push(
        createValidationError({
          error_code: "ContentLockMissing",
          check_id: "content_lock",
          file: "approval.md",
          path: `content_lock.${file}`,
          problem: "Required file is missing from the approval content lock.",
          why: "approval.md must lock every file in the five-file folder.",
          fix: "Add the required file row and current SHA-256 hash to approval.md.",
          docs_url: "docs/validator.md#contentlockmissing",
          blocking: true
        })
      );
      continue;
    }

    const actualHash = file === "approval.md" ? sha256ApprovalSelfHash(texts[file]) : sha256NormalizedText(texts[file]);
    if (expectedHash !== actualHash) {
      errors.push(
        createValidationError({
          error_code: "ContentLockMismatch",
          check_id: "content_lock",
          file: "approval.md",
          path: `content_lock.${file}`,
          problem: "Content lock hash does not match current file contents.",
          why: "approval.md must prove the reviewed file contents have not changed.",
          fix: "Review the file, then update approval.md with the current SHA-256 hash.",
          docs_url: "docs/validator.md#contentlockmismatch",
          blocking: true
        })
      );
    }
  }

  return errors;
}

function validateApprovalState(approvalText: string): ValidationError[] {
  const approvalStateDeclarations = [...approvalText.matchAll(/^Approval state:\s*(.*)$/gim)];
  if (approvalStateDeclarations.length > 1) {
    return [
      createValidationError({
        error_code: "ApprovalStateBlocked",
        check_id: "approval_state",
        file: "approval.md",
        path: "approval_state",
        problem: "Multiple approval state declarations are present.",
        why: "approval.md must declare exactly one approval state so the reviewed state cannot be ambiguous.",
        fix: "Keep one Approval state line and remove the duplicates.",
        docs_url: "docs/validator.md#approvalstateblocked",
        blocking: true
      })
    ];
  }

  const approvalState = normalizeApprovalState(approvalStateDeclarations[0]?.[1]);
  if (approvalState && allowedApprovalStates.has(approvalState)) {
    return [];
  }
  const isKnownBlockedState = approvalState ? blockedApprovalStates.has(approvalState) : false;

  return [
    createValidationError({
      error_code: "ApprovalStateBlocked",
      check_id: "approval_state",
      file: "approval.md",
      path: "approval_state",
      problem: approvalState ? (isKnownBlockedState ? "Approval state is blocked." : "Approval state is unsupported.") : "Approval state is missing.",
      why: "The folder cannot pass validation unless approval.md uses an explicitly supported non-blocking approval state.",
      fix: "Resolve approval blockers and set Approval state to draft.",
      docs_url: "docs/validator.md#approvalstateblocked",
      blocking: true
    })
  ];
}

function normalizeApprovalState(value: string | undefined): string | undefined {
  const normalized = value
    ?.trim()
    .toLowerCase()
    .replace(/[\s_-]+/g, "_");
  if (!normalized) {
    return undefined;
  }
  return normalized;
}

function parseContentLockRows(markdown: string): Map<RequiredFolderFile, string> {
  const rows = new Map<RequiredFolderFile, string>();

  for (const line of markdown.split("\n")) {
    const cells = line.split("|").map((cell) => cell.trim());
    const file = cells[1];
    const hash = cells[2];
    if (!file || !hash || !requiredFolderFiles.includes(file as RequiredFolderFile) || !/^sha256:[a-f0-9]{64}$/.test(hash)) {
      continue;
    }
    rows.set(file as RequiredFolderFile, hash);
  }

  return rows;
}

function validationChecks(errors: readonly ValidationError[], skippedChecks: readonly CheckId[] = []): ValidationCheck[] {
  const failedChecks = new Set(errors.map((error) => error.check_id));
  const skipped = new Set(skippedChecks);

  return checkIds.map((checkId) => {
    const status = failedChecks.has(checkId) ? "failed" : skipped.has(checkId) ? "skipped" : "passed";
    return {
      check_id: checkId,
      status,
      blocking: failedChecks.has(checkId),
      message: validationCheckMessage(checkId, status)
    };
  });
}

function validationCheckMessage(checkId: CheckId, status: ValidationCheck["status"]): string {
  if (status === "skipped") {
    return `${checkId} skipped because an earlier validation stage failed.`;
  }
  return `${checkId} ${status}.`;
}
