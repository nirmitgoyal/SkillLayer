export class SkillLayerError extends Error {
  readonly code: string;
  readonly statusCode: number;
  readonly context: Record<string, unknown>;

  constructor(code: string, message: string, statusCode: number, context: Record<string, unknown>) {
    super(message);
    this.name = new.target.name;
    this.code = code;
    this.statusCode = statusCode;
    this.context = context;
  }
}

export class ValidationFailureError extends SkillLayerError {
  constructor(message: string, context: Record<string, unknown>) {
    super("validation_failure", message, 400, context);
  }
}

export class UpstreamServiceError extends SkillLayerError {
  constructor(message: string, context: Record<string, unknown>) {
    super("upstream_service_error", message, 502, context);
  }
}

export class RuntimeConfigurationError extends SkillLayerError {
  constructor(message: string, context: Record<string, unknown>) {
    super("runtime_configuration_error", message, 500, context);
  }
}

export class SourceRateLimitError extends SkillLayerError {
  constructor(message: string, context: Record<string, unknown>) {
    super("source_rate_limited", message, 429, context);
  }
}
