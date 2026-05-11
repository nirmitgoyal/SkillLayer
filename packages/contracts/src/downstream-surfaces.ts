export const downstreamSurfaceIds = ["chat_surface", "voice_surface"] as const;
export type DownstreamSurfaceId = (typeof downstreamSurfaceIds)[number];

export const downstreamSurfaceLabels = {
  chat_surface: "Chat surface",
  voice_surface: "Voice surface"
} as const satisfies Record<DownstreamSurfaceId, string>;

export const coverageStates = ["complete", "incomplete", "not_applicable"] as const;
export type CoverageState = (typeof coverageStates)[number];

export type DownstreamSurfaceSummary = {
  [Id in DownstreamSurfaceId]: {
    id: Id;
    label: (typeof downstreamSurfaceLabels)[Id];
    coverage: CoverageState;
  };
}[DownstreamSurfaceId];
