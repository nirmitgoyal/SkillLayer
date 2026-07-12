import { Text } from "@opal/components";
import { cn } from "@opal/utils";

interface CandidateSummaryProps {
  sourceCount: number;
  testsPass: number;
  testsFail: number;
  similarityPct: number | null;
  contradictions: number;
}

interface Stat {
  label: string;
  value: string;
  warn?: boolean;
}

export default function CandidateSummary({
  sourceCount,
  testsPass,
  testsFail,
  similarityPct,
  contradictions,
}: CandidateSummaryProps) {
  const stats: Stat[] = [
    { label: "Sources", value: String(sourceCount) },
    { label: "Tests", value: `${testsPass} pass · ${testsFail} fail` },
    {
      label: "Overlap",
      value: similarityPct === null ? "—" : `${Math.round(similarityPct)}%`,
    },
    {
      label: "Contradictions",
      value: String(contradictions),
      warn: contradictions > 0,
    },
  ];
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-6 gap-y-2">
      {stats.map((stat) => (
        <div key={stat.label} className="flex min-w-0 items-baseline gap-2">
          <Text font="secondary-action" color="text-02">
            {stat.label}
          </Text>
          <span className={cn(stat.warn && "text-status-warning-05")}>
            <Text
              font="main-ui-action"
              color={stat.warn ? "inherit" : "text-05"}
            >
              {stat.value}
            </Text>
          </span>
        </div>
      ))}
    </div>
  );
}
