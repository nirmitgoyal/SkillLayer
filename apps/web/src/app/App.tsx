import { useCallback, useState } from "react";

import { SkillsTab } from "../features/skills/SkillsTab";
import type { SessionToken } from "../shared/api/client";

const localDevToken: SessionToken = "local-dev";

export function App() {
  const [notice, setNotice] = useState("");
  const handleSkillsError = useCallback((message: string) => setNotice(message), []);

  return (
    <div className="app">
      <SkillsTab token={localDevToken} onError={handleSkillsError} />
      <div className="live-region" role="status" aria-live="polite">
        {notice}
      </div>
    </div>
  );
}
