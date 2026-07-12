import SkilllayerSkillDetailPage from "@/sections/skilllayer/SkilllayerSkillDetailPage";

interface SkillPageProps {
  params: Promise<{ skillSlug: string }>;
  searchParams: Promise<{
    source_bundle_hash?: string | string[];
    run_id?: string | string[];
  }>;
}

function firstQueryValue(
  value: string | string[] | undefined
): string | undefined {
  if (Array.isArray(value)) {
    return value[0];
  }
  return value;
}

export default async function SkillPage({
  params,
  searchParams,
}: SkillPageProps) {
  const { skillSlug } = await params;
  const query = await searchParams;

  return (
    <SkilllayerSkillDetailPage
      skillSlug={skillSlug}
      sourceBundleHash={firstQueryValue(query.source_bundle_hash)}
      runId={firstQueryValue(query.run_id)}
    />
  );
}
