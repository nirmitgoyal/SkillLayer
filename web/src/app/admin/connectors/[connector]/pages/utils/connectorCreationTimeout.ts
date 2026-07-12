export type ConnectorCreationRaceResult = { isTimeout?: true } | void;

export function didConnectorCreationTimeout(
  result: ConnectorCreationRaceResult
): boolean {
  return result?.isTimeout === true;
}
