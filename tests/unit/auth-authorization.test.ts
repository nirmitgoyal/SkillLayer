import { describe, expect, it } from "vitest";
import {
  authorizedSessionUser,
  parseAllowedEmails,
  type AuthSessionUser,
} from "@/lib/auth/authorization";

describe("auth authorization", () => {
  it("parses allowed email lists case-insensitively", () => {
    const allowedEmails = parseAllowedEmails(" Ada@Example.com,grace@example.com ,, ADA@example.com ");

    expect(allowedEmails).toEqual(["ada@example.com", "grace@example.com"]);
  });

  it("authorizes a session user when the email is allowlisted", () => {
    const sessionUser: AuthSessionUser = {
      email: "Ada@Example.com",
      id: "user_ada",
      image: null,
      name: "Ada Lovelace",
    };

    expect(authorizedSessionUser(sessionUser, "ada@example.com")).toEqual({
      email: "Ada@Example.com",
      id: "user_ada",
      image: null,
      initials: "AL",
      name: "Ada Lovelace",
    });
  });

  it("rejects sessions without an allowlisted email", () => {
    const sessionUser: AuthSessionUser = {
      email: "mallory@example.com",
      id: "user_mallory",
      image: null,
      name: "Mallory",
    };

    expect(authorizedSessionUser(sessionUser, "ada@example.com")).toBeNull();
  });
});
