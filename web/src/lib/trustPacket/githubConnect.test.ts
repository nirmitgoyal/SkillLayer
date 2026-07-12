import {
  getGitHubReconnectBannerSpec,
  resolveRepoPickerMode,
  mapCallbackOutcome,
  CALLBACK_OUTCOMES,
} from "@/lib/trustPacket/githubConnect";

describe("getGitHubReconnectBannerSpec", () => {
  it("maps app_uninstalled -> error/Reconnect", () => {
    const spec = getGitHubReconnectBannerSpec("app_uninstalled", "acme/skills");
    expect(spec).toMatchObject({
      tier: "error",
      recoveryLabel: "Reconnect GitHub",
    });
    expect(spec!.title).toMatch(/revoked/i);
    expect(spec!.body).toContain("acme/skills");
  });
  it("maps permission_denied -> error/Review repo access", () => {
    const spec = getGitHubReconnectBannerSpec(
      "permission_denied",
      "acme/skills"
    );
    expect(spec).toMatchObject({
      tier: "error",
      recoveryLabel: "Review repo access",
    });
  });
  it("maps repo_moved -> warning/Re-select repository", () => {
    const spec = getGitHubReconnectBannerSpec("repo_moved", "acme/skills");
    expect(spec).toMatchObject({
      tier: "warning",
      recoveryLabel: "Re-select repository",
    });
  });
  it("returns null for null/healthy publish_state", () => {
    expect(getGitHubReconnectBannerSpec(null, "acme/skills")).toBeNull();
  });
});

describe("resolveRepoPickerMode", () => {
  it("0 granted -> grant", () => {
    expect(resolveRepoPickerMode([])).toBe("grant");
  });
  it("1 granted -> auto-confirm", () => {
    expect(resolveRepoPickerMode(["acme/skills"])).toBe("auto");
  });
  it("many granted -> select", () => {
    expect(resolveRepoPickerMode(["a/b", "a/c"])).toBe("select");
  });
});

describe("mapCallbackOutcome", () => {
  it("success body -> success", () => {
    const o = mapCallbackOutcome({
      ok: true,
      body: {
        status: "success",
        account_login: "acme",
        target_repo: "acme/skills",
      },
    });
    expect(o.kind).toBe("success");
  });
  it("abandoned body -> abandoned", () => {
    expect(
      mapCallbackOutcome({ ok: true, body: { status: "abandoned" } }).kind
    ).toBe("abandoned");
  });
  it("CSRF_FAILURE -> state_mismatch", () => {
    expect(
      mapCallbackOutcome({ ok: false, errorCode: "CSRF_FAILURE" }).kind
    ).toBe("state_mismatch");
  });
  it("TP_GITHUB_INSTALL_WRONG_ORG -> wrong_org", () => {
    expect(
      mapCallbackOutcome({
        ok: false,
        errorCode: "TP_GITHUB_INSTALL_WRONG_ORG",
      }).kind
    ).toBe("wrong_org");
  });
  it("TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS -> no_admin_rights (covers pending-org-approval)", () => {
    expect(
      mapCallbackOutcome({
        ok: false,
        errorCode: "TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS",
      }).kind
    ).toBe("no_admin_rights");
  });
  it("TP_GITHUB_INSTALL_NO_REPOS_GRANTED -> no_repos_granted", () => {
    expect(
      mapCallbackOutcome({
        ok: false,
        errorCode: "TP_GITHUB_INSTALL_NO_REPOS_GRANTED",
      }).kind
    ).toBe("no_repos_granted");
  });
  it("unknown error -> generic_error (named, never bare-500)", () => {
    expect(
      mapCallbackOutcome({ ok: false, errorCode: "SOMETHING_ELSE" }).kind
    ).toBe("generic_error");
  });
  it("exposes all seven named outcome kinds", () => {
    expect(CALLBACK_OUTCOMES).toEqual(
      expect.arrayContaining([
        "success",
        "abandoned",
        "state_mismatch",
        "wrong_org",
        "no_admin_rights",
        "no_repos_granted",
        "pending_org_approval",
      ])
    );
  });
});
