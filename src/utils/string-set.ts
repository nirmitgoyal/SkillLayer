export function sameStringSet(left: readonly string[], right: readonly string[]): boolean {
  const leftSet = new Set(left);
  const rightSet = new Set(right);

  return left.length === right.length && leftSet.size === left.length && rightSet.size === right.length && right.every((value) => leftSet.has(value));
}
