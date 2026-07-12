import { SvgUsers } from "@opal/icons";
import type { AdminRouteEntry } from "@/lib/admin-routes";

/**
 * Single source of truth for every operator route: path, icon, page-header
 * title, and sidebar label. Operator routes are gated by
 * `requireOperatorAuth` (is_cloud_superuser).
 */
export const OPERATOR_ROUTES = {
  COMPANIES: {
    path: "/operator/companies",
    icon: SvgUsers,
    title: "Companies",
    sidebarLabel: "Companies",
  },
} as const satisfies Record<string, AdminRouteEntry>;
