import type { ReviewDetail, ReviewQueueItem, RoleName } from "@skilllayer/contracts";

const apiBase = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:4173";

export type SessionToken = "local-dev" | "local-manager" | "local-admin";

export type LocalUser = {
  id: string;
  orgId: string;
  roles: RoleName[];
  displayName: string;
  email?: string;
};

export type AdminUser = {
  id: string;
  displayName: string;
  email: string;
  roles: RoleName[];
};

async function request<T>(token: SessionToken, path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, {
    ...init,
    headers: {
      "content-type": "application/json",
      authorization: `Bearer ${token}`,
      ...(init.headers ?? {})
    }
  });

  if (!response.ok) {
    let errorMessage: string;
    try {
      const error = (await response.json()) as { code: string; message: string };
      errorMessage = `${error.code}: ${error.message}`;
    } catch {
      const text = await response.text().catch(() => response.statusText);
      errorMessage = `${response.status}: ${text}`;
    }
    throw new Error(errorMessage);
  }

  return (await response.json()) as T;
}

export function listReviews(token: SessionToken): Promise<{ items: ReviewQueueItem[] }> {
  return request(token, "/api/reviews");
}

export async function getReview(token: SessionToken, reviewId: string): Promise<ReviewDetail> {
  const response = await request<{ review: ReviewDetail }>(token, `/api/reviews/${encodeURIComponent(reviewId)}`);
  return response.review;
}

export function importReview(token: SessionToken): Promise<{ ok: true; reviewId: string }> {
  return request(token, "/api/reviews/import", { method: "POST" });
}

export function saveDraft(token: SessionToken, reviewId: string, input: { file: string; content: string }) {
  return request(token, `/api/reviews/${encodeURIComponent(reviewId)}/draft`, {
    method: "POST",
    body: JSON.stringify(input)
  });
}

export function addComment(token: SessionToken, reviewId: string, input: { body: string }) {
  return request(token, `/api/reviews/${encodeURIComponent(reviewId)}/comments`, {
    method: "POST",
    body: JSON.stringify(input)
  });
}

export function submitReview(token: SessionToken, reviewId: string) {
  return request(token, `/api/reviews/${encodeURIComponent(reviewId)}/submit`, {
    method: "POST"
  });
}

export function getMe(token: SessionToken): Promise<{ user: LocalUser }> {
  return request(token, "/api/me");
}

export function listAdminUsers(token: SessionToken): Promise<{ users: AdminUser[] }> {
  return request(token, "/api/admin/users");
}
