export const roleNames = ["dev", "manager", "admin"] as const;

export type RoleName = (typeof roleNames)[number];
