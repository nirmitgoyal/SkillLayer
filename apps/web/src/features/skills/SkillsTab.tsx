import { useCallback, useEffect, useRef, useState } from "react";
import type { SkillListItem } from "@skilllayer/contracts";

import { listSkills, type SessionToken } from "../../shared/api/client";
import { SkillStatusPill } from "./SkillStatusPill";

type SkillsTabProps = {
  token: SessionToken;
  onError?: (message: string) => void;
};

const refreshIntervalMs = 3_000;

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function skillIdentity(skill: SkillListItem): string {
  return skill.agentSkillName;
}

export function SkillsTab({ token, onError }: SkillsTabProps) {
  const [skills, setSkills] = useState<SkillListItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState("");
  const requestGeneration = useRef(0);
  const inFlight = useRef(false);
  const pollTimeout = useRef<number | undefined>(undefined);
  const abortController = useRef<AbortController | undefined>(undefined);

  const refresh = useCallback(
    async (options: { showLoading: boolean }) => {
      if (inFlight.current) {
        return;
      }

      const generation = requestGeneration.current + 1;
      requestGeneration.current = generation;
      inFlight.current = true;
      abortController.current?.abort();
      const controller = new AbortController();
      abortController.current = controller;

      if (options.showLoading) {
        setIsLoading(true);
      }
      setError("");

      try {
        const response = await listSkills(token, controller.signal);
        if (requestGeneration.current !== generation) {
          return;
        }

        setSkills(response.items);
      } catch (loadError) {
        if (isAbortError(loadError)) {
          return;
        }

        if (requestGeneration.current !== generation) {
          return;
        }

        const message = loadError instanceof Error ? loadError.message : "Unable to load skills.";
        setError(message);
        onError?.(message);
      } finally {
        if (requestGeneration.current === generation) {
          inFlight.current = false;
          if (abortController.current === controller) {
            abortController.current = undefined;
          }
        }

        if (requestGeneration.current === generation) {
          setIsLoading(false);
        }
      }
    },
    [onError, token]
  );

  useEffect(() => {
    let cancelled = false;

    async function poll(showLoading: boolean): Promise<void> {
      await refresh({ showLoading });
      if (!cancelled) {
        pollTimeout.current = window.setTimeout(() => void poll(false), refreshIntervalMs);
      }
    }

    void poll(true);

    return () => {
      cancelled = true;
      if (pollTimeout.current !== undefined) {
        window.clearTimeout(pollTimeout.current);
      }
      abortController.current?.abort();
      abortController.current = undefined;
      requestGeneration.current += 1;
      inFlight.current = false;
    };
  }, [refresh]);

  return (
    <main className="app-main skills-tab" aria-labelledby="skills-heading">
      <div className="skills-tab__heading">
        <div>
          <p className="skills-tab__eyebrow">Skills</p>
          <h1 id="skills-heading">Skills</h1>
        </div>
        <button className="secondary-button" type="button" onClick={() => void refresh({ showLoading: true })}>
          Refresh
        </button>
      </div>

      {error ? (
        <p className="error-text" role="alert">
          {error}
        </p>
      ) : null}

      <section className="skills-list" aria-label="Updated skills" aria-busy={isLoading ? "true" : "false"} aria-live="polite" aria-atomic="true">
        {isLoading && skills.length === 0 ? <p className="muted-text">Loading skills...</p> : null}
        {!isLoading && skills.length === 0 ? <p className="empty-state">No updated skills.</p> : null}
        {skills.length > 0 ? (
          <ul className="skills-list__items">
            {skills.map((skill) => (
              <li className="skills-row" key={skillIdentity(skill)}>
                <div className="skills-row__name">
                  <span className="skills-row__display-name">{skill.displayName}</span>
                </div>
                <div className="skills-row__status">
                  <SkillStatusPill status={skill.status} />
                </div>
              </li>
            ))}
          </ul>
        ) : null}
      </section>
    </main>
  );
}
