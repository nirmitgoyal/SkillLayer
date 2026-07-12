"use client";

import { useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Button, Text } from "@opal/components";
import { SvgArrowLeft, SvgShield, SvgTerminal } from "@opal/icons";

import * as SettingsLayouts from "@/layouts/settings-layouts";
import { trustPacketErrorDetail } from "@/lib/trustPacket/errors";
import {
  runCandidatePlayground,
  useCandidateReview,
} from "@/lib/trustPacket/svc";
import type { PlaygroundRunResult } from "@/lib/trustPacket/candidates";
import InputTextArea from "@/refresh-components/inputs/InputTextArea";

const PRESET_INPUTS: { label: string; value: Record<string, unknown> }[] = [
  { label: "Empty object", value: {} },
  {
    label: "Sample query",
    value: { query: "What is the candidate skill's primary function?" },
  },
  {
    label: "Edge case",
    value: { query: "", context: null },
  },
];

const DEFAULT_INPUT = JSON.stringify({ query: "" }, null, 2);

type PlayState =
  | { kind: "ready" }
  | { kind: "running" }
  | { kind: "result"; result: PlaygroundRunResult }
  | { kind: "error"; message: string };

interface ResultPanelProps {
  result: PlaygroundRunResult;
}

function ResultPanel({ result }: ResultPanelProps) {
  return (
    <section aria-label="Playground result">
      <div className="flex flex-col gap-4 rounded-08 border border-border-01 bg-background-tint-00 p-6">
        <div className="flex items-center gap-2">
          <Text font="heading-h3" color="text-04">
            {result.verdict}
          </Text>
          <Text font="secondary-action" color="text-03">
            {`· ${String(result.grounded_source_count)} source${result.grounded_source_count === 1 ? "" : "s"} cited`}
          </Text>
        </div>
        <Text as="p" font="main-ui-body" color="text-04">
          {result.summary}
        </Text>
        <details>
          <summary className="cursor-pointer select-none list-none">
            <Text as="span" font="secondary-action" color="text-03">
              Show reasoning ›
            </Text>
          </summary>
          <div className="mt-3 whitespace-pre-wrap">
            <Text as="p" font="secondary-body" color="text-03">
              {result.reasoning}
            </Text>
          </div>
        </details>
      </div>
    </section>
  );
}

function RunningPanel() {
  return (
    <section aria-label="Running playground" aria-busy="true">
      <div className="flex flex-col gap-4 rounded-08 border border-border-01 bg-background-tint-00 p-6">
        <div className="h-5 w-32 animate-pulse rounded bg-background-tint-01" />
        <div className="h-4 w-full animate-pulse rounded bg-background-tint-01" />
        <div className="h-4 w-3/4 animate-pulse rounded bg-background-tint-01" />
        <div className="h-4 w-1/2 animate-pulse rounded bg-background-tint-01" />
        <Text font="secondary-body" color="text-03">
          Running candidate skill against your input…
        </Text>
      </div>
    </section>
  );
}

interface SkilllayerCandidatePlaygroundProps {
  candidateId: string;
}

export default function SkilllayerCandidatePlayground({
  candidateId,
}: SkilllayerCandidatePlaygroundProps) {
  const router = useRouter();
  const { data } = useCandidateReview(candidateId);

  const [inputText, setInputText] = useState(DEFAULT_INPUT);
  const [inputError, setInputError] = useState<string | null>(null);
  const [playState, setPlayState] = useState<PlayState>({ kind: "ready" });

  const errorRegionId = useId();
  const editorId = useId();
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  function applyPreset(value: Record<string, unknown>) {
    setInputText(JSON.stringify(value, null, 2));
    setInputError(null);
    textareaRef.current?.focus();
  }

  async function handleRun() {
    setInputError(null);

    let parsed: Record<string, unknown>;
    try {
      const raw: unknown = JSON.parse(inputText);
      if (typeof raw !== "object" || raw === null || Array.isArray(raw)) {
        setInputError(
          "Input must be a JSON object { … }, not an array or primitive."
        );
        return;
      }
      parsed = raw as Record<string, unknown>;
    } catch {
      setInputError("Invalid JSON. Fix the syntax and try again.");
      return;
    }

    setPlayState({ kind: "running" });
    try {
      const result = await runCandidatePlayground(candidateId, {
        input: parsed,
      });
      setPlayState({ kind: "result", result });
    } catch (err) {
      setPlayState({
        kind: "error",
        message: trustPacketErrorDetail(
          err,
          "The playground run failed. Check your input and try again."
        ),
      });
    }
  }

  const isRunning = playState.kind === "running";
  const candidateName = data?.name;

  return (
    <SettingsLayouts.Root width="full">
      <SettingsLayouts.Header
        icon={SvgShield}
        title={
          candidateName
            ? `${candidateName} — Playground`
            : "Candidate Playground"
        }
        description="Read-only sandbox. Test the candidate skill against sample inputs. No state is mutated."
        divider
        rightChildren={
          <Button
            prominence="secondary"
            size="md"
            icon={SvgArrowLeft}
            onClick={() =>
              router.push(
                `/app/skills/candidates/${candidateId}` as Parameters<
                  typeof router.push
                >[0]
              )
            }
          >
            Back to review
          </Button>
        }
      />

      <SettingsLayouts.Body>
        <div className="mx-auto flex w-full max-w-[1080px] flex-col gap-6">
          {/* Input panel */}
          <section aria-labelledby="playground-input-heading">
            <div className="flex flex-col gap-4 rounded-08 border border-border-01 bg-background-tint-00 p-6">
              <h2 id="playground-input-heading">
                <Text as="span" font="heading-h3" color="text-04">
                  Test input
                </Text>
              </h2>

              {/* Preset chips — real Opal Buttons per a11y requirement */}
              <div
                role="group"
                aria-label="Preset inputs"
                className="flex flex-wrap gap-2"
              >
                {PRESET_INPUTS.map((preset) => (
                  <Button
                    key={preset.label}
                    prominence="secondary"
                    size="xs"
                    onClick={() => applyPreset(preset.value)}
                    disabled={isRunning}
                  >
                    {preset.label}
                  </Button>
                ))}
              </div>

              {/* JSON editor — labeled and keyboard-operable */}
              <div className="flex flex-col gap-1">
                <label
                  htmlFor={editorId}
                  className="font-sans text-sm font-medium text-text-03"
                >
                  JSON input
                </label>
                <InputTextArea
                  id={editorId}
                  ref={textareaRef}
                  value={inputText}
                  onChange={(e) => {
                    setInputText(e.target.value);
                    setInputError(null);
                  }}
                  variant={
                    isRunning ? "disabled" : inputError ? "error" : "primary"
                  }
                  rows={8}
                  spellCheck={false}
                  aria-describedby={inputError ? errorRegionId : undefined}
                  aria-invalid={inputError ? "true" : undefined}
                  placeholder='{ "query": "…" }'
                />
                {/* errors announced via aria-live per a11y requirement */}
                <div
                  id={errorRegionId}
                  role="alert"
                  aria-live="assertive"
                  aria-atomic="true"
                  className="min-h-[1.25rem]"
                >
                  {inputError && (
                    <Text font="secondary-body" color="text-03">
                      {inputError}
                    </Text>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-3">
                <Button
                  prominence="primary"
                  size="md"
                  icon={SvgTerminal}
                  onClick={() => void handleRun()}
                  disabled={isRunning}
                >
                  {isRunning ? "Running…" : "Run"}
                </Button>
                {playState.kind !== "ready" && !isRunning && (
                  <Button
                    prominence="secondary"
                    size="md"
                    onClick={() => setPlayState({ kind: "ready" })}
                  >
                    Clear result
                  </Button>
                )}
              </div>
            </div>
          </section>

          {playState.kind === "running" && <RunningPanel />}

          {playState.kind === "result" && (
            <ResultPanel result={playState.result} />
          )}

          {playState.kind === "error" && (
            /* error panel — aria-live so screen readers announce it */
            <section
              aria-label="Playground error"
              aria-live="assertive"
              aria-atomic="true"
            >
              <div className="flex flex-col gap-3 rounded-08 border border-status-error-01 bg-background-tint-00 p-6">
                <Text as="h2" font="heading-h3" color="text-04">
                  Run failed
                </Text>
                <Text as="p" font="secondary-body" color="text-03">
                  {playState.message}
                </Text>
                <Button
                  prominence="secondary"
                  size="sm"
                  onClick={() => setPlayState({ kind: "ready" })}
                >
                  Dismiss
                </Button>
              </div>
            </section>
          )}
        </div>
      </SettingsLayouts.Body>
    </SettingsLayouts.Root>
  );
}
