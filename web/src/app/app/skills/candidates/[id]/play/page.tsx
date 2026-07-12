import SkilllayerCandidatePlayground from "@/sections/skilllayer/SkilllayerCandidatePlayground";

interface PlaygroundPageProps {
  params: Promise<{ id: string }>;
}

export default async function PlaygroundPage({ params }: PlaygroundPageProps) {
  const { id } = await params;
  return <SkilllayerCandidatePlayground candidateId={id} />;
}
