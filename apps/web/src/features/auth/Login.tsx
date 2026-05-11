import type { SessionToken } from "../../shared/api/client";

export type Persona = {
  label: "Dev" | "Manager" | "Admin";
  token: SessionToken;
};

const personas: Persona[] = [
  { label: "Dev", token: "local-dev" },
  { label: "Manager", token: "local-manager" },
  { label: "Admin", token: "local-admin" }
];

type LoginProps = {
  activeToken: SessionToken;
  onPersonaChange: (token: SessionToken) => void;
};

export function Login({ activeToken, onPersonaChange }: LoginProps) {
  return (
    <section className="persona-switcher" aria-label="Local persona">
      {personas.map((persona) => (
        <button
          className="persona-switcher__button"
          aria-pressed={activeToken === persona.token}
          key={persona.token}
          type="button"
          onClick={() => onPersonaChange(persona.token)}
        >
          {persona.label}
        </button>
      ))}
    </section>
  );
}
