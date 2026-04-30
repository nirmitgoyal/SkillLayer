import { SkillLayerError } from "@/lib/domain/errors";

export function errorToResponse(error: unknown): Response {
  if (error instanceof SkillLayerError) {
    return Response.json(
      {
        error: {
          code: error.code,
          message: error.message,
          context: error.context,
        },
      },
      { status: error.statusCode },
    );
  }
  return Response.json(
    {
      error: {
        code: "internal_error",
        message: error instanceof Error ? error.message : "Unknown error",
        context: {},
      },
    },
    { status: 500 },
  );
}
