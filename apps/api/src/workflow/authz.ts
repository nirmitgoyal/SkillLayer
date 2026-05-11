import type { AuthContext, RoleName } from "../../../../packages/contracts/src/index.js";

export function hasRole(auth: AuthContext, role: RoleName): boolean {
  return auth.roles.includes(role);
}

export function requireRole(auth: AuthContext, role: RoleName): { ok: true } | { ok: false; message: string } {
  if (hasRole(auth, role)) {
    return { ok: true };
  }

  return { ok: false, message: `Requires ${role} role.` };
}
