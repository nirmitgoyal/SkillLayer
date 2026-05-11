export const downstreamSurfaceIds = ["chat_surface", "voice_surface"] as const;
export type DownstreamSurfaceId = (typeof downstreamSurfaceIds)[number];

export const downstreamSurfaceLabels: Record<DownstreamSurfaceId, string> = {
  chat_surface: "Chat surface",
  voice_surface: "Voice surface"
};

export const coverageStates = ["complete", "incomplete", "not_applicable"] as const;
export type CoverageState = (typeof coverageStates)[number];
