export interface AuthSessionUser {
  email?: string | null;
  id: string;
  image?: string | null;
  name?: string | null;
}

export interface AuthorizedSessionUser {
  email: string;
  id: string;
  image: string | null;
  initials: string;
  name: string;
}

function normalizedEmail(value: string): string {
  return value.trim().toLowerCase();
}

function nonEmptyEmail(value: string): string | null {
  const email = normalizedEmail(value);
  return email.length > 0 ? email : null;
}

export function parseAllowedEmails(rawValue: string): string[] {
  const seenEmails = new Set<string>();
  const parsedEmails: string[] = [];
  for (const value of rawValue.split(",")) {
    const email = nonEmptyEmail(value);
    if (!email || seenEmails.has(email)) {
      continue;
    }
    seenEmails.add(email);
    parsedEmails.push(email);
  }
  return parsedEmails;
}

function displayNameForUser(user: AuthSessionUser, email: string): string {
  const name = user.name?.trim();
  return name && name.length > 0 ? name : email;
}

function initialsFromName(name: string, email: string): string {
  const words = name
    .split(/[\s._-]+/)
    .map((word) => word.trim())
    .filter((word) => word.length > 0);
  const sourceWords = words.length > 0 ? words : [email];
  return sourceWords
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() ?? "")
    .join("");
}

export function authorizedSessionUser(
  user: AuthSessionUser | null | undefined,
  rawAllowedEmails: string,
): AuthorizedSessionUser | null {
  const rawEmail = user?.email;
  const email = rawEmail ? nonEmptyEmail(rawEmail) : null;
  if (!user || !rawEmail || !email) {
    return null;
  }
  const allowedEmails = parseAllowedEmails(rawAllowedEmails);
  if (!allowedEmails.includes(email)) {
    return null;
  }
  const name = displayNameForUser(user, rawEmail);
  return {
    email: rawEmail,
    id: user.id,
    image: user.image ?? null,
    initials: initialsFromName(name, rawEmail),
    name,
  };
}
