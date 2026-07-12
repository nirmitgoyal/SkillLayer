import { Text } from "@opal/components";

import type { TrustPacketProjection } from "@/lib/trustPacket/types";

interface SkilllayerActionScriptReviewProps {
  projection: TrustPacketProjection;
}

// HR-X: the script body is untrusted LLM-authored code. It is rendered ONLY as a
// JSX string child inside <pre> — React escapes text children. NEVER use
// dangerouslySetInnerHTML, highlight.js, or any markdown interpreter here.
export function SkilllayerActionScriptReview({
  projection,
}: SkilllayerActionScriptReviewProps) {
  const scripts = projection.script_artifacts ?? [];
  if (scripts.length === 0) return null;

  const egress = projection.egress_summary ?? null;
  const verdict = projection.scan_verdict ?? null;

  return (
    <section
      aria-labelledby="skilllayer-action-script-review-heading"
      className="flex min-w-0 flex-col gap-3 rounded-08 border border-border-01 bg-background-tint-00 p-4"
    >
      <Text
        as="h2"
        font="heading-h3"
        color="text-04"
        id="skilllayer-action-script-review-heading"
      >
        Action script review
      </Text>

      {/* HR-FATIGUE: egress summary is the PRIMARY review artifact — first + prominent. */}
      {egress ? (
        <div className="flex min-w-0 flex-col gap-2 rounded-08 border border-border-02 bg-background-neutral-01 p-3">
          <Text font="main-content-emphasis" color="text-04">
            What this script can do
          </Text>
          <Text font="secondary-body" color="text-03">
            {`Action: ${egress.action} · Reversible: ${
              egress.reversible ? "Yes" : "No"
            }`}
          </Text>

          <Text font="secondary-action" color="text-03">
            Network egress (allowlist)
          </Text>
          <ul className="flex min-w-0 flex-col gap-1">
            {egress.allowed_hosts.map((host) => (
              <li key={host} className="min-w-0 break-all">
                <Text font="secondary-mono" color="text-04">
                  {host}
                </Text>
              </li>
            ))}
            {egress.allowed_endpoints.map((endpoint) => (
              <li key={endpoint} className="min-w-0 break-all">
                <Text font="secondary-mono" color="text-04">
                  {endpoint}
                </Text>
              </li>
            ))}
          </ul>

          <Text font="secondary-action" color="text-03">
            Credentials it reads (names only)
          </Text>
          <ul className="flex min-w-0 flex-col gap-1">
            {egress.required_env_vars.map((name) => (
              <li key={name} className="min-w-0 break-all">
                <Text font="secondary-mono" color="text-04">
                  {name}
                </Text>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {verdict ? (
        <Text
          font="secondary-action"
          color={verdict.status === "passed" ? "text-03" : "text-01"}
        >
          {`Safety scan: ${verdict.status}`}
        </Text>
      ) : null}

      {scripts.map((s) => (
        <div key={s.path} className="flex min-w-0 flex-col gap-1">
          <Text font="secondary-action" color="text-03">
            {s.path}
          </Text>
          {/* HR-X: raw JSX text child inside <pre>. No dangerouslySetInnerHTML, no hljs, no markdown. */}
          <pre className="min-w-0 overflow-auto whitespace-pre-wrap break-all rounded-08 border border-border-02 bg-background-neutral-01 p-3 font-mono text-sm text-text-04">
            {s.body}
          </pre>
        </div>
      ))}
    </section>
  );
}
