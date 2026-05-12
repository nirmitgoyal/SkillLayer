import { useCallback, useEffect, useRef, useState } from "react";

import { Login } from "../features/auth/Login";
import { SkillsTab } from "../features/skills/SkillsTab";
import { getMe, type LocalUser, type SessionToken } from "../shared/api/client";

const defaultToken: SessionToken = "local-dev";

export function App() {
  const [token, setToken] = useState<SessionToken>(defaultToken);
  const [user, setUser] = useState<LocalUser | undefined>(undefined);
  const [notice, setNotice] = useState("");
  const requestGeneration = useRef(0);
  const handleSkillsError = useCallback((message: string) => setNotice(message), []);

  useEffect(() => {
    const generation = requestGeneration.current + 1;
    requestGeneration.current = generation;
    setUser(undefined);
    setNotice("Persona changed.");

    getMe(token)
      .then((response) => {
        if (requestGeneration.current === generation) {
          setUser(response.user);
        }
      })
      .catch((error: unknown) => {
        if (requestGeneration.current === generation) {
          setNotice(error instanceof Error ? error.message : "Unable to load local user.");
        }
      });
  }, [token]);

  return (
    <div className="app">
      <header className="app-topbar">
        <Login activeToken={token} onPersonaChange={setToken} />
        <div className="app-topbar__user">
          <span>{user?.displayName ?? "Local reviewer"}</span>
          <span>{user?.roles.join(", ") ?? "dev"}</span>
        </div>
      </header>
      <SkillsTab token={token} onError={handleSkillsError} />
      <div className="live-region" role="status" aria-live="polite">
        {notice}
      </div>
    </div>
  );
}
