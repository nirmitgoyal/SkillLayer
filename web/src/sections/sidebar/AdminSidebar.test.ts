import { ADMIN_ROUTES } from "@/lib/admin-routes";
import type { CombinedSettings } from "@/interfaces/settings";
import { ALLOWED_ADMIN_SIDEBAR_PATHS, buildItems } from "./AdminSidebar";

const EXPECTED_ADMIN_HREFS = [
  ADMIN_ROUTES.CHAT_PREFERENCES.path,
  ADMIN_ROUTES.INDEXING_STATUS.path,
  ADMIN_ROUTES.ADD_CONNECTOR.path,
  ADMIN_ROUTES.INDEX_SETTINGS.path,
  ADMIN_ROUTES.USERS.path,
];

function allowedLinksFor(settings: CombinedSettings) {
  return buildItems(false, false, false, settings, false, true, false)
    .filter((item) => ALLOWED_ADMIN_SIDEBAR_PATHS.has(item.link))
    .map((item) => item.link);
}

describe("AdminSidebar items", () => {
  it("keeps skiLLLayer admin tabs visible when vector DB is disabled", () => {
    const settings = {
      settings: {
        vector_db_enabled: false,
        needs_reindexing: false,
        opensearch_indexing_enabled: false,
      },
    } as CombinedSettings;

    expect(allowedLinksFor(settings)).toEqual(EXPECTED_ADMIN_HREFS);
  });
});
