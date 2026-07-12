import SkilllayerCandidateDetail from "@/sections/skilllayer/SkilllayerCandidateDetail";

interface CandidatePageProps {
  params: Promise<{ id: string }>;
}

export default async function CandidatePage({ params }: CandidatePageProps) {
  const { id } = await params;
  return <SkilllayerCandidateDetail candidateId={id} />;
}
