import { useEffect, useState } from "react";

import { listAdminUsers, type AdminUser, type SessionToken } from "../../shared/api/client";
import { StatusPill } from "../../shared/components/StatusPill";

type AdminUsersProps = {
  token: SessionToken;
};

export function AdminUsers({ token }: AdminUsersProps) {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<string>("");

  useEffect(() => {
    let cancelled = false;

    async function loadUsers() {
      setStatus("loading");
      setError("");
      setUsers([]);

      try {
        const response = await listAdminUsers(token);
        if (!cancelled) {
          setUsers(response.users);
          setStatus("ready");
        }
      } catch (adminError) {
        if (!cancelled) {
          setUsers([]);
          setError(adminError instanceof Error ? adminError.message : "Unable to load users.");
          setStatus("error");
        }
      }
    }

    void loadUsers();

    return () => {
      cancelled = true;
    };
  }, [token]);

  return (
    <section className="admin-users" aria-labelledby="admin-users-heading">
      <div className="section-heading">
        <h2 id="admin-users-heading">Admin users</h2>
        <StatusPill label={status === "ready" ? "Local roles" : status} tone={status === "error" ? "red" : "neutral"} />
      </div>
      {status === "error" ? <p className="error-text">{error}</p> : null}
      <div className="user-table" role="table" aria-label="Local seeded users">
        <div className="user-table__row user-table__row--header" role="row">
          <span role="columnheader">User</span>
          <span role="columnheader">Email</span>
          <span role="columnheader">Roles</span>
        </div>
        {users.map((user) => (
          <div className="user-table__row" role="row" key={user.id}>
            <span role="cell">{user.displayName}</span>
            <span role="cell">{user.email}</span>
            <span role="cell">{user.roles.join(", ")}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
