"use client";

import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  Database,
  ExternalLink,
  FileQuestion,
  FileText,
  Filter,
  GitCommit,
  Home,
  Library,
  Loader2,
  MessageSquare,
  Pencil,
  RefreshCw,
  Save,
  Search,
  UserPlus,
  X,
  XCircle,
} from "lucide-react";
import Image from "next/image";
import { useEffect, useMemo, useState } from "react";
import { authClient } from "@/lib/auth/client";
import type { AuthorizedSessionUser } from "@/lib/auth/authorization";

type View = "home" | "sources" | "review-queue" | "review" | "registry";

type Tone = "neutral" | "success" | "warning" | "danger" | "info" | "muted" | "lavender";

type SkillStatus = "approved" | "draft" | "stale" | "disabled" | "conflict_detected";

interface RegistryRow {
  id: string;
  title: string;
  domain: string;
  version: string;
  status: "approved" | "draft" | "stale" | "disabled";
  owner: string;
  retrievable: boolean;
  usage: string;
  compiledYaml: string;
}

interface EditingSkill {
  id: string;
  title: string;
  owner: string;
  domain: string;
  yaml: string;
}

interface SourceSummary {
  id: string;
  type: "slack" | "notion" | "gmail" | "linear";
  displayName: string;
  status: "connected" | "syncing" | "paused" | "error";
  scope: string[];
  objectCount: number;
  permissionsMode: "source_acl";
  lastSyncAt: string | null;
  rateLimitedUntil: string | null;
}

type ConnectableSource = "slack" | "notion" | "linear";

type SourceType = SourceSummary["type"];

type SourceCardStatus = SourceSummary["status"] | "optional";

type SourceCardKind = "live" | "optional";

type SourceSyncState = "in-progress" | "completed" | "paused" | "error";

type SourceSyncIcon = "loader" | "check" | "x" | "alert";

interface SourceLogoMetadata {
  color: string;
  iconSlug: string;
  shortLabel: string;
}

interface SourceStatusMetadata {
  tone: Tone;
  label: string;
}

interface SourceCardViewModel {
  connector: ConnectableSource | null;
  displayName: string;
  id: string;
  kind: SourceCardKind;
  lastSyncAt: string | null;
  objectLabel: string;
  permissionsMode: SourceSummary["permissionsMode"] | null;
  rateLimitedUntil: string | null;
  status: SourceCardStatus;
  type: SourceType;
}

interface SourceSyncMetadata {
  background: string;
  border: string;
  color: string;
  icon: SourceSyncIcon;
  label: string;
}

interface SyncJobSummary {
  id: string;
  sourceId: string | null;
  status: "started" | "completed" | "paused" | "error";
  startedAt: string;
  completedAt: string | null;
  objectsIndexed: number;
  message: string;
}

interface PendingConnectorAuth {
  source: ConnectableSource;
  state: string;
  sessionId: string;
}

type PendingConnectorAuths = Partial<Record<ConnectableSource, PendingConnectorAuth>>;

interface SkillLayerAppProps {
  user: AuthorizedSessionUser;
}

const CONNECTABLE_SOURCES: ConnectableSource[] = ["slack", "notion", "linear"];

const SOURCE_TYPE_ORDER: Record<SourceType, number> = {
  slack: 0,
  notion: 1,
  gmail: 2,
  linear: 3,
};

const SOURCE_LOGOS: Record<SourceType, SourceLogoMetadata> = {
  slack: {
    color: "#4A154B",
    iconSlug: "slack",
    shortLabel: "S",
  },
  notion: {
    color: "#000000",
    iconSlug: "notion/000000",
    shortLabel: "N",
  },
  gmail: {
    color: "#EA4335",
    iconSlug: "gmail",
    shortLabel: "G",
  },
  linear: {
    color: "#5E6AD2",
    iconSlug: "linear",
    shortLabel: "L",
  },
};

const toneClasses: Record<Tone, string> = {
  neutral: "bg-[#F8F7FC] text-[#000E38] border-[#E7E2F5]",
  success: "bg-emerald-50 text-emerald-700 border-emerald-200",
  warning: "bg-amber-50 text-amber-800 border-amber-200",
  danger: "bg-rose-50 text-rose-700 border-rose-200",
  info: "bg-blue-50 text-blue-700 border-blue-200",
  muted: "bg-slate-50 text-slate-600 border-slate-200",
  lavender: "bg-[#F1ECFE] text-[#3D2E7C] border-[#D8CAFD]",
};

const refundYaml = `skill:
  id: customer_ops.refunds.handle_refund_request
  title: Handle customer refund request
  domain: Customer Operations
  version: "1.0.0"
  status: approved
  owner:
    name: Support Ops Lead
    team: Customer Operations
    contact: support-ops@example.com
  summary: Determine whether a customer refund can be granted, requires approval, or must be denied.
  decision_rules:
    - id: rule_refund_small_amount
      if: "refund_amount <= 1 and no fraud_flag and account is not enterprise"
      then: "Agent may approve refund using billing tool."
      risk_level: low
      evidence_ids: [ev_refund_policy_doc_001]
    - id: rule_refund_manager_approval
      if: "refund_amount > 1 or account is enterprise"
      then: "Escalate to Support Manager before action."
      risk_level: high
      evidence_ids: [ev_refund_policy_doc_002, ev_slack_refunds_014]
  freshness:
    review_interval_days: 30
    last_reviewed_at: "2026-04-29"
    expires_at: "2026-05-29"`;

async function responseErrorMessage(response: Response): Promise<string> {
  const body = await response.text();
  if (body.length === 0) {
    return `Request failed with status ${response.status}`;
  }
  try {
    const parsed = JSON.parse(body) as { error?: { message?: string } };
    return parsed.error?.message ?? body;
  } catch {
    return body;
  }
}

async function fetchSourceSummaries(): Promise<SourceSummary[]> {
  const response = await fetch("/api/sources");
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response));
  }
  const body = (await response.json()) as { sources: SourceSummary[] };
  return body.sources;
}

async function fetchSkillRegistryRows(): Promise<RegistryRow[]> {
  const response = await fetch("/api/skills");
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response));
  }
  const body = (await response.json()) as { skills: RegistryRow[] };
  return body.skills;
}

function openConnectorAuthWindow(label: string): Window {
  const authWindow = window.open("about:blank", "_blank");
  if (!authWindow) {
    throw new Error(`${label} OAuth window was blocked. Allow pop-ups and try again.`);
  }
  authWindow.opener = null;
  return authWindow;
}

function navigateConnectorAuthWindow(authWindow: Window, authorizationUrl: string): void {
  authWindow.location.href = authorizationUrl;
}

function pendingConnectorAuthsWithoutSource(
  pending: PendingConnectorAuths,
  source: ConnectableSource,
): PendingConnectorAuths {
  return CONNECTABLE_SOURCES.reduce<PendingConnectorAuths>(
    (nextPending, pendingSource): PendingConnectorAuths => {
      const pendingAuth = pending[pendingSource];
      if (pendingSource === source || !pendingAuth) {
        return nextPending;
      }
      return {
        ...nextPending,
        [pendingSource]: pendingAuth,
      };
    },
    {},
  );
}

function formatDateTime(value: string | null): string {
  if (!value) {
    return "Never";
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

export function SkillLayerApp(props: SkillLayerAppProps): React.ReactElement {
  const [view, setView] = useState<View>("home");
  const [syncingSource, setSyncingSource] = useState<ConnectableSource | null>(null);
  const [signingOut, setSigningOut] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [conflictResolved, setConflictResolved] = useState(false);
  const [approved, setApproved] = useState(false);
  const [registryRows, setRegistryRows] = useState<RegistryRow[]>([]);
  const [sources, setSources] = useState<SourceSummary[]>([]);
  const [sourcesLoaded, setSourcesLoaded] = useState(false);
  const [skillsLoading, setSkillsLoading] = useState(true);
  const [skillsError, setSkillsError] = useState<string | null>(null);
  const [pendingConnectorAuths, setPendingConnectorAuths] = useState<PendingConnectorAuths>({});

  function showToast(message: string): void {
    setToast(message);
    window.setTimeout(() => setToast(null), 3_000);
  }

  async function signOut(): Promise<void> {
    setSigningOut(true);
    try {
      const response = await authClient.signOut();
      if (response.error) {
        throw new Error(response.error.message ?? "Sign out failed");
      }
      window.location.assign("/auth/sign-in");
    } catch (error) {
      setSigningOut(false);
      showToast(error instanceof Error ? error.message : "Sign out failed");
    }
  }

  async function loadSources(): Promise<void> {
    try {
      setSources(await fetchSourceSummaries());
    } catch (error) {
      showToast(error instanceof Error ? error.message : "Failed to load sources");
    } finally {
      setSourcesLoaded(true);
    }
  }

  async function loadSkills(): Promise<void> {
    setSkillsLoading(true);
    setSkillsError(null);
    try {
      setRegistryRows(await fetchSkillRegistryRows());
    } catch (error) {
      setSkillsError(error instanceof Error ? error.message : "Failed to load skills");
    } finally {
      setSkillsLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    void fetchSourceSummaries()
      .then((nextSources) => {
        if (!active) {
          return;
        }
        setSources(nextSources);
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }
        const message = error instanceof Error ? error.message : "Failed to load sources";
        setToast(message);
        window.setTimeout(() => setToast(null), 3_000);
      })
      .finally(() => {
        if (active) {
          setSourcesLoaded(true);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    void fetchSkillRegistryRows()
      .then((skills) => {
        if (!active) {
          return;
        }
        setRegistryRows(skills);
        setSkillsError(null);
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }
        setSkillsError(error instanceof Error ? error.message : "Failed to load skills");
      })
      .finally(() => {
        if (active) {
          setSkillsLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  async function connectConnector(source: ConnectableSource): Promise<void> {
    const label = connectorLabel(source);
    let authWindow: Window | null = null;
    try {
      authWindow = openConnectorAuthWindow(label);
      setPendingConnectorAuths((pending) => pendingConnectorAuthsWithoutSource(pending, source));
      const response = await fetch(`/api/connectors/${source}/start`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      if (!response.ok) {
        throw new Error(await responseErrorMessage(response));
      }
      const body = (await response.json()) as {
        authorizationUrl: string;
        state: string;
        sessionId: string;
      };
      setPendingConnectorAuths((pending) => ({
        ...pending,
        [source]: {
          source,
          state: body.state,
          sessionId: body.sessionId,
        },
      }));
      navigateConnectorAuthWindow(authWindow, body.authorizationUrl);
      showToast(`${label} OAuth started · finish install in the opened tab`);
    } catch (error) {
      authWindow?.close();
      showToast(error instanceof Error ? error.message : `${label} OAuth start failed`);
    }
  }

  async function claimConnector(source: ConnectableSource): Promise<void> {
    const label = connectorLabel(source);
    const pendingAuth = pendingConnectorAuths[source];
    if (!pendingAuth) {
      showToast(`No ${label} OAuth session is pending`);
      return;
    }
    try {
      const response = await fetch(`/api/connectors/${source}/claim`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          state: pendingAuth.state,
          sessionId: pendingAuth.sessionId,
        }),
      });
      if (response.status === 202) {
        showToast(`${label} OAuth is not ready yet`);
        return;
      }
      if (!response.ok) {
        throw new Error(await responseErrorMessage(response));
      }
      setPendingConnectorAuths((pending) => {
        const nextPending = { ...pending };
        delete nextPending[source];
        return nextPending;
      });
      await loadSources();
      showToast(`${label} connected`);
    } catch (error) {
      showToast(error instanceof Error ? error.message : `${label} OAuth claim failed`);
    }
  }

  async function runSync(source: ConnectableSource): Promise<void> {
    const label = connectorLabel(source);
    setSyncingSource(source);
    showToast(`${label} incremental sync started · honoring source ACLs`);
    try {
      const response = await fetch("/api/sync/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source }),
      });
      if (!response.ok) {
        throw new Error(await responseErrorMessage(response));
      }
      const body = (await response.json()) as { job: SyncJobSummary };
      await loadSources();
      showToast(`Sync complete · ${syncObjectLabel(source, body.job.objectsIndexed)}`);
    } catch (error) {
      showToast(error instanceof Error ? error.message : `${label} sync failed`);
    } finally {
      setSyncingSource(null);
    }
  }

  async function runSlackSync(): Promise<void> {
    await runSync("slack");
  }

  function approveRefundSkill(): void {
    setApproved(true);
    setRegistryRows((rows) =>
      rows.map((row) =>
        row.id === "customer_ops.refunds.handle_refund_request"
          ? {
              ...row,
              version: "1.0.0",
              status: "approved",
              usage: "148 retrievals · 39 reviews",
            }
          : row,
      ),
    );
    showToast("Approved skill v1 · now retrievable by agents");
  }

  async function saveRegistrySkill(id: string, values: EditingSkill, mode: "draft" | "commit"): Promise<boolean> {
    const endpoint = mode === "draft" ? "save-draft" : "commit";
    try {
      const response = await fetch(`/api/skills/${id}/${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(values),
      });
      if (!response.ok) {
        throw new Error(await responseErrorMessage(response));
      }
      await loadSkills();
      showToast(
        mode === "draft"
          ? `Saved as draft · ${id} not retrievable by agents`
          : `Committed ${id} · new approved version published`,
      );
      return true;
    } catch (error) {
      showToast(error instanceof Error ? error.message : `Failed to save ${id}`);
      return false;
    }
  }

  return (
    <div className="flex min-h-screen w-full flex-col bg-[#F8F7FC] text-[#000E38] sm:h-screen sm:flex-row">
      <Shell view={view} setView={setView} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar onSignOut={signOut} signingOut={signingOut} user={props.user} />
        <main className="min-w-0 flex-1 overflow-auto">
          {view === "home" && <HomeScreen setView={setView} onSync={runSlackSync} />}
          {view === "sources" && (
            <SourcesScreen
              onClaimConnector={claimConnector}
              onConnectConnector={connectConnector}
              onSync={runSync}
              pendingConnectorAuths={pendingConnectorAuths}
              sourcesLoaded={sourcesLoaded}
              sources={sources}
              syncingSource={syncingSource}
            />
          )}
          {view === "review-queue" && <ReviewQueueScreen setView={setView} />}
          {view === "review" && (
            <SkillReviewScreen
              approved={approved}
              conflictResolved={conflictResolved}
              setConflictResolved={setConflictResolved}
              setView={setView}
              onApprove={approveRefundSkill}
            />
          )}
          {view === "registry" && (
            <RegistryScreen
              error={skillsError}
              loading={skillsLoading}
              rows={registryRows}
              setView={setView}
              onSave={saveRegistrySkill}
            />
          )}
        </main>
      </div>
      {toast ? (
        <div className="fixed bottom-6 right-6 z-50 max-w-[360px] rounded-xl border border-[#D8CAFD] bg-white px-4 py-3 text-[13px] text-[#000E38] shadow-lg">
          {toast}
        </div>
      ) : null}
    </div>
  );
}

function Shell(props: {
  view: View;
  setView: (view: View) => void;
}): React.ReactElement {
  const items: Array<{ id: View; label: string; icon: typeof Home; badge: string | null }> = [
    { id: "home", label: "Home", icon: Home, badge: null },
    { id: "sources", label: "Sources", icon: Database, badge: null },
    { id: "review-queue", label: "Review Skills", icon: ClipboardCheck, badge: "4" },
    { id: "registry", label: "Skill Registry", icon: Library, badge: null },
  ];

  return (
    <aside className="flex w-full shrink-0 flex-col border-b border-[#E7E2F5] bg-white sm:w-[240px] sm:border-b-0 sm:border-r">
      <div className="flex items-center gap-2.5 border-b border-[#E7E2F5] px-5 py-5">
        <LogoMark />
        <span className="text-[18px] font-semibold">SkillLayer</span>
      </div>
      <nav className="flex gap-1 overflow-x-auto px-3 py-2 sm:flex-1 sm:flex-col sm:overflow-visible sm:py-4">
        {items.map((item) => {
          const Icon = item.icon;
          const active = props.view === item.id || (props.view === "review" && item.id === "review-queue");
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => props.setView(item.id)}
              className="flex shrink-0 items-center gap-3 rounded-lg px-3 py-2 text-left transition-colors sm:w-full"
              style={{
                background: active ? "#F1ECFE" : "transparent",
                color: active ? "#000E38" : "#46507A",
              }}
            >
              <Icon size={16} />
              <span className="flex-1 text-[14px]">{item.label}</span>
              {item.badge ? (
                <span className="rounded-full bg-[#D8CAFD] px-2 py-0.5 text-[11px] text-[#3D2E7C]">
                  {item.badge}
                </span>
              ) : null}
            </button>
          );
        })}
      </nav>
      <div className="hidden border-t border-[#E7E2F5] px-4 py-4 text-[12px] text-[#46507A] sm:block">
        Evidence first. Human approved. Agent ready.
      </div>
    </aside>
  );
}

function TopBar(props: {
  onSignOut: () => void;
  signingOut: boolean;
  user: AuthorizedSessionUser;
}): React.ReactElement {
  return (
    <header className="flex items-center justify-between border-b border-[#E7E2F5] bg-white px-4 py-3 sm:px-8">
      <div className="flex items-center gap-3">
        <div
          aria-label="Current workspace"
          className="rounded-lg border border-[#E7E2F5] bg-[#F8F7FC] px-3 py-1.5 text-[13px] text-[#000E38]"
          role="status"
        >
          Pilot Workspace 1
        </div>
      </div>
      <div className="flex items-center gap-3 text-[12px] text-[#46507A]">
        <div className="hidden text-right sm:block">
          <div className="text-[13px] font-medium text-[#000E38]">{props.user.name}</div>
          <div className="text-[11px] text-[#46507A]">{props.user.email}</div>
        </div>
        <div
          aria-label={`${props.user.name} account`}
          className="flex h-8 w-8 items-center justify-center rounded-full bg-[#F1ECFE] text-[13px] text-[#3D2E7C]"
          role="img"
        >
          {props.user.initials}
        </div>
        <button
          className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-[#E7E2F5] bg-white px-3 py-1.5 text-[12px] text-[#46507A] disabled:opacity-60"
          disabled={props.signingOut}
          onClick={props.onSignOut}
          type="button"
        >
          {props.signingOut ? <Loader2 className="animate-spin" size={12} /> : null}
          Sign out
        </button>
      </div>
    </header>
  );
}

function LogoMark(): React.ReactElement {
  return (
    <div className="grid h-8 w-8 place-items-center rounded-lg bg-[#000E38] text-[13px] font-semibold text-white">
      SL
    </div>
  );
}

function ScreenHeader(props: {
  title: string;
  subtitle: string;
  action: React.ReactNode;
}): React.ReactElement {
  return (
    <div className="mb-6 flex items-end justify-between gap-4">
      <div>
        <h1 className="m-0 text-[22px] font-semibold text-[#000E38]">{props.title}</h1>
        <p className="mt-1 text-[13px] text-[#46507A]">{props.subtitle}</p>
      </div>
      {props.action}
    </div>
  );
}

function Badge(props: { tone: Tone; children: React.ReactNode; dot: boolean }): React.ReactElement {
  return (
    <span
      className={`inline-flex max-w-full flex-wrap items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] ${toneClasses[props.tone]}`}
    >
      {props.dot ? <span className="h-1.5 w-1.5 rounded-full bg-current" /> : null}
      {props.children}
    </span>
  );
}

function SkillStatusBadge(props: { status: SkillStatus }): React.ReactElement {
  const map: Record<SkillStatus, { tone: Tone; label: string }> = {
    approved: { tone: "success", label: "Approved" },
    draft: { tone: "muted", label: "Draft" },
    stale: { tone: "warning", label: "Stale" },
    disabled: { tone: "danger", label: "Disabled" },
    conflict_detected: { tone: "danger", label: "Conflict detected" },
  };
  const meta = map[props.status];
  return <Badge tone={meta.tone} dot={false}>{meta.label}</Badge>;
}

function RiskBadge(props: { risk: "low" | "medium" | "high" }): React.ReactElement {
  const tone = props.risk === "high" ? "danger" : props.risk === "medium" ? "warning" : "success";
  return <Badge tone={tone} dot={false}>Risk: {props.risk[0].toUpperCase() + props.risk.slice(1)}</Badge>;
}

function HomeScreen(props: {
  setView: (view: View) => void;
  onSync: () => void;
}): React.ReactElement {
  return (
    <section className="relative mx-auto max-w-[1200px] px-10 py-8">
      <div className="mb-8 flex items-start justify-between">
        <div className="flex items-start gap-4">
          <LogoMark />
          <div>
            <div className="text-[24px] font-semibold text-[#000E38]">SkillLayer</div>
            <div className="mt-0.5 text-[#46507A]">Turn company knowledge into AI-ready skills.</div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={props.onSync}
            className="inline-flex items-center gap-2 rounded-lg border border-[#E7E2F5] bg-white px-4 py-2 text-[13px]"
          >
            <RefreshCw size={14} />
            Run incremental sync
          </button>
          <button
            type="button"
            onClick={() => props.setView("review-queue")}
            className="inline-flex items-center gap-2 rounded-lg bg-[#000E38] px-4 py-2 text-[13px] text-white"
          >
            Review skills
            <ArrowRight size={14} />
          </button>
        </div>
      </div>
      <div className="mb-6 grid grid-cols-4 gap-4">
        <Kpi label="Connected sources" value="4" tone="lavender" />
        <Kpi label="Source objects indexed" value="1,284" tone="neutral" />
        <Kpi label="Workflows discovered" value="10" tone="neutral" />
        <Kpi label="Approved skills live" value="3" tone="success" />
      </div>
      <div className="grid grid-cols-3 gap-4">
        <RiskCard
          count="3"
          label="Unresolved conflicts"
          hint="Docs vs. Slack disagree on refund threshold."
          tone="danger"
          onClick={() => props.setView("review-queue")}
        />
        <RiskCard
          count="2"
          label="Stale skills"
          hint="Source documents updated since last review."
          tone="warning"
          onClick={() => props.setView("review-queue")}
        />
        <RiskCard
          count="7"
          label="High-risk challenges need human review"
          hint="Verdict: needs_human · refund_amount > $1"
          tone="warning"
          onClick={() => props.setView("review-queue")}
        />
      </div>
    </section>
  );
}

function Kpi(props: {
  label: string;
  value: string;
  tone: "lavender" | "success" | "neutral";
}): React.ReactElement {
  const accent = props.tone === "lavender" ? "#D8CAFD" : props.tone === "success" ? "#86EFAC" : "#E7E2F5";
  return (
    <div className="rounded-2xl border border-[#E7E2F5] bg-white p-5">
      <div className="text-[12px] text-[#46507A]">{props.label}</div>
      <div className="mt-2 flex items-baseline gap-2">
        <div className="text-[28px] font-semibold text-[#000E38]">{props.value}</div>
        <div className="h-1.5 flex-1 rounded-full" style={{ background: accent }} />
      </div>
    </div>
  );
}

function RiskCard(props: {
  count: string;
  label: string;
  hint: string;
  tone: "danger" | "warning";
  onClick: () => void;
}): React.ReactElement {
  const colors =
    props.tone === "danger"
      ? { border: "#FECACA", bg: "#FEF2F2", text: "#9F1239" }
      : { border: "#FDE68A", bg: "#FFFBEB", text: "#92400E" };
  return (
    <div className="flex flex-col gap-3 rounded-2xl border p-5" style={{ borderColor: colors.border, background: colors.bg }}>
      <div className="flex items-baseline gap-2">
        <div className="text-[28px] font-semibold" style={{ color: colors.text }}>{props.count}</div>
        <div className="text-[13px]" style={{ color: colors.text }}>{props.label}</div>
      </div>
      <div className="text-[12px] text-[#46507A]">{props.hint}</div>
      <button
        type="button"
        onClick={props.onClick}
        className="inline-flex self-start items-center gap-1 rounded-lg border bg-white px-3 py-1.5 text-[12px]"
        style={{ borderColor: colors.border, color: colors.text }}
      >
        Open queue
        <ArrowRight size={12} />
      </button>
    </div>
  );
}

function sourceObjectLabel(type: SourceType, count: number): string {
  if (type === "slack") {
    return `${count} messages`;
  }
  if (type === "notion") {
    return `${count} docs`;
  }
  if (type === "gmail") {
    return `${count} conversations`;
  }
  return `${count} tickets`;
}

function sourceConnector(type: SourceType): ConnectableSource | null {
  if (type === "slack" || type === "notion" || type === "linear") {
    return type;
  }
  return null;
}

function sourceCardViewModels(sources: SourceSummary[]): SourceCardViewModel[] {
  const presentConnectors = new Set(
    sources
      .map((source) => sourceConnector(source.type))
      .filter((connector): connector is ConnectableSource => connector !== null),
  );
  const liveCards = sources.map(sourceCardViewModelFromSummary);
  const optionalCards = CONNECTABLE_SOURCES.filter((source) => !presentConnectors.has(source)).map(
    optionalSourceCardViewModel,
  );
  return [...liveCards, ...optionalCards].sort(sourceCardViewModelSort);
}

function sourceCardViewModelFromSummary(source: SourceSummary): SourceCardViewModel {
  return {
    connector: sourceConnector(source.type),
    displayName: source.displayName,
    id: source.id,
    kind: "live",
    lastSyncAt: source.lastSyncAt,
    objectLabel: sourceObjectLabel(source.type, source.objectCount),
    permissionsMode: source.permissionsMode,
    rateLimitedUntil: source.rateLimitedUntil,
    status: source.status,
    type: source.type,
  };
}

function optionalSourceCardViewModel(source: ConnectableSource): SourceCardViewModel {
  return {
    connector: source,
    displayName: connectorLabel(source),
    id: `optional_${source}`,
    kind: "optional",
    lastSyncAt: null,
    objectLabel: sourceObjectLabel(source, 0),
    permissionsMode: null,
    rateLimitedUntil: null,
    status: "optional",
    type: source,
  };
}

function sourceCardViewModelSort(left: SourceCardViewModel, right: SourceCardViewModel): number {
  const orderDifference = SOURCE_TYPE_ORDER[left.type] - SOURCE_TYPE_ORDER[right.type];
  if (orderDifference !== 0) {
    return orderDifference;
  }
  return left.displayName.localeCompare(right.displayName);
}

function sourceStatusMetadata(status: SourceCardStatus): SourceStatusMetadata {
  const metadata: Record<SourceCardStatus, SourceStatusMetadata> = {
    connected: { tone: "success", label: "Connected" },
    syncing: { tone: "info", label: "Syncing" },
    paused: { tone: "warning", label: "Paused" },
    error: { tone: "danger", label: "Error" },
    optional: { tone: "neutral", label: "Optional" },
  };
  return metadata[status];
}

function sourceSyncState(source: SourceCardViewModel, syncingSource: ConnectableSource | null): SourceSyncState {
  if (source.connector && syncingSource === source.connector) {
    return "in-progress";
  }
  if (source.status === "syncing") {
    return "in-progress";
  }
  if (source.status === "error") {
    return "error";
  }
  if (source.status === "paused" || source.rateLimitedUntil) {
    return "paused";
  }
  return "completed";
}

function sourceSyncMetadata(state: SourceSyncState): SourceSyncMetadata {
  const metadata: Record<SourceSyncState, SourceSyncMetadata> = {
    "in-progress": {
      background: "#EFF6FF",
      border: "#BFDBFE",
      color: "#1D4ED8",
      icon: "loader",
      label: "Sync in-progress",
    },
    completed: {
      background: "#DCFCE7",
      border: "#86EFAC",
      color: "#15803D",
      icon: "check",
      label: "Sync Completed",
    },
    paused: {
      background: "#FFFBEB",
      border: "#FDE68A",
      color: "#92400E",
      icon: "alert",
      label: "Sync paused",
    },
    error: {
      background: "#FEE2E2",
      border: "#FCA5A5",
      color: "#B91C1C",
      icon: "x",
      label: "Error occurred while syncing",
    },
  };
  return metadata[state];
}

function connectorLabel(source: ConnectableSource): string {
  if (source === "slack") {
    return "Slack";
  }
  if (source === "linear") {
    return "Linear";
  }
  return "Notion";
}

function syncObjectLabel(source: ConnectableSource, count: number): string {
  if (source === "slack") {
    return `${count} messages indexed`;
  }
  if (source === "linear") {
    return `${count} tickets indexed`;
  }
  return `${count} pages indexed`;
}

function SourcesScreen(props: {
  onClaimConnector: (source: ConnectableSource) => void;
  onConnectConnector: (source: ConnectableSource) => void;
  onSync: (source: ConnectableSource) => void;
  pendingConnectorAuths: PendingConnectorAuths;
  sourcesLoaded: boolean;
  sources: SourceSummary[];
  syncingSource: ConnectableSource | null;
}): React.ReactElement {
  const cards = props.sourcesLoaded ? sourceCardViewModels(props.sources) : [];
  const syncInProgress = props.syncingSource !== null;
  return (
    <section className="mx-auto max-w-[1200px] px-5 py-8 sm:px-10">
      <div className="mb-6 flex items-end justify-between">
        <h1 className="m-0 text-[22px] font-semibold text-[#000E38]">Sources & Ingestion</h1>
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {cards.map((source) => (
          <div key={source.id} className="relative min-w-0">
            {source.kind === "live" && source.status === "connected" && !syncInProgress ? (
              <ConnectedSourcePill />
            ) : null}
            <SourceCard
              onClaimConnector={props.onClaimConnector}
              onConnectConnector={props.onConnectConnector}
              onSync={props.onSync}
              pendingConnectorAuths={props.pendingConnectorAuths}
              source={source}
              syncingSource={props.syncingSource}
              syncInProgress={syncInProgress}
            />
          </div>
        ))}
      </div>
      <div className="mt-6 flex items-center justify-end" />
    </section>
  );
}

function ConnectedSourcePill(): React.ReactElement {
  return (
    <div
      className="absolute right-3 top-3 z-10 flex items-center gap-1.5 rounded-full px-2 py-0.5"
      style={{ background: "#DCFCE7", border: "1px solid #86EFAC" }}
      title="Connected"
    >
      <span
        className="h-1.5 w-1.5 rounded-full"
        style={{ background: "#16A34A", boxShadow: "0 0 0 3px rgba(22,163,74,0.15)" }}
      />
      <span className="text-[10px] text-[#15803D]">Connected</span>
    </div>
  );
}

function SourceCard(props: {
  onClaimConnector: (source: ConnectableSource) => void;
  onConnectConnector: (source: ConnectableSource) => void;
  onSync: (source: ConnectableSource) => void;
  pendingConnectorAuths: PendingConnectorAuths;
  source: SourceCardViewModel;
  syncingSource: ConnectableSource | null;
  syncInProgress: boolean;
}): React.ReactElement {
  const connector = props.source.connector;
  const logo = SOURCE_LOGOS[props.source.type];
  const status = sourceStatusMetadata(props.source.status);
  const sync = sourceSyncMetadata(sourceSyncState(props.source, props.syncingSource));
  const pendingAuth = connector ? props.pendingConnectorAuths[connector] : undefined;
  const isCurrentSync = connector === props.syncingSource;

  return (
    <article
      aria-label={`${props.source.displayName} source`}
      className="flex min-w-0 flex-col gap-3 rounded-2xl border border-[#E7E2F5] bg-white p-5"
    >
      {props.source.kind === "live" ? (
        <div
          className="flex max-w-full items-center gap-1.5 rounded-md border px-2.5 py-1 text-[12px]"
          style={{ background: sync.background, borderColor: sync.border, color: sync.color }}
        >
          <SourceSyncIcon icon={sync.icon} />
          <span className="min-w-0 break-words leading-tight">{sync.label}</span>
        </div>
      ) : null}

      <div className="flex items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <SourceLogo logo={logo} name={props.source.displayName} />
          <div className="min-w-0">
            <div className="break-words text-[15px] font-medium leading-tight text-[#000E38]">
              {props.source.displayName}
            </div>
          </div>
        </div>
        <Badge tone={status.tone} dot>
          {status.label}
        </Badge>
      </div>

      <div className="flex flex-1 flex-col gap-3">
        <Row label="Objects indexed" value={props.source.objectLabel} />
        {props.source.kind === "live" && props.source.permissionsMode ? (
          <div className="flex items-center gap-2">
            <Badge tone="lavender" dot={false}>ACL captured</Badge>
            <Badge tone="muted" dot={false}>{props.source.permissionsMode}</Badge>
            <Badge tone="muted" dot={false}>Redacted PII</Badge>
          </div>
        ) : null}
        {props.source.kind === "live" ? (
          <div className="break-words text-[12px] text-[#46507A]">
            Last sync: {formatDateTime(props.source.lastSyncAt)}
          </div>
        ) : null}
      </div>

      {connector ? (
        <div
          className={`flex items-center border-t border-[#E7E2F5] pt-2 ${
            props.source.kind === "optional" ? "justify-end" : "justify-between"
          }`}
        >
          {props.source.kind === "optional" ? (
            <SourceConnectButton
              connector={connector}
              onClaimConnector={props.onClaimConnector}
              onConnectConnector={props.onConnectConnector}
              pendingAuth={Boolean(pendingAuth)}
              variant="primary"
            />
          ) : (
            <div className="flex w-full flex-col items-stretch gap-2 sm:w-auto sm:flex-row sm:items-center">
              <SourceConnectButton
                connector={connector}
                onClaimConnector={props.onClaimConnector}
                onConnectConnector={props.onConnectConnector}
                pendingAuth={Boolean(pendingAuth)}
                variant="secondary"
              />
              <button
                type="button"
                onClick={() => props.onSync(connector)}
                disabled={props.syncInProgress}
                className="inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md border border-[#E7E2F5] bg-white px-2.5 py-1 text-[12px] text-[#46507A] disabled:opacity-60"
              >
                <RefreshCw size={12} className={isCurrentSync ? "animate-spin" : ""} />
                Sync Data Manually
              </button>
            </div>
          )}
        </div>
      ) : null}
    </article>
  );
}

function SourceConnectButton(props: {
  connector: ConnectableSource;
  onClaimConnector: (source: ConnectableSource) => void;
  onConnectConnector: (source: ConnectableSource) => void;
  pendingAuth: boolean;
  variant: "primary" | "secondary";
}): React.ReactElement {
  const label = connectorLabel(props.connector);
  if (props.pendingAuth) {
    return (
      <button
        type="button"
        onClick={() => props.onClaimConnector(props.connector)}
        className="inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md border border-[#E7E2F5] bg-white px-2.5 py-1 text-[12px] text-[#46507A]"
      >
        <CheckCircle2 size={12} />
        Check {label}
      </button>
    );
  }
  if (props.variant === "primary") {
    return (
      <button
        type="button"
        onClick={() => props.onConnectConnector(props.connector)}
        className="rounded-md px-3 py-1 text-[12px] text-white"
        style={{ background: "#000E38" }}
      >
        Connect
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={() => props.onConnectConnector(props.connector)}
      className="inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md border border-[#E7E2F5] bg-white px-2.5 py-1 text-[12px] text-[#46507A]"
    >
      <RefreshCw size={12} />
      Re-connect
    </button>
  );
}

function SourceLogo(props: { logo: SourceLogoMetadata; name: string }): React.ReactElement {
  const [imageFailed, setImageFailed] = useState(false);
  const [imageLoaded, setImageLoaded] = useState(false);
  const imageUrl = `https://cdn.simpleicons.org/${props.logo.iconSlug}`;
  const showImage = imageLoaded && !imageFailed;
  return (
    <div
      aria-label={`${props.name} logo`}
      className="relative flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-[#E7E2F5] text-[14px] font-semibold"
      role="img"
      style={{
        background: showImage ? "#FFFFFF" : props.logo.color,
        color: showImage ? props.logo.color : "#FFFFFF",
      }}
    >
      {showImage ? null : props.logo.shortLabel}
      {imageFailed ? null : (
        <Image
          alt=""
          className="absolute h-5 w-5 object-contain"
          height={20}
          onLoad={() => setImageLoaded(true)}
          onError={() => setImageFailed(true)}
          src={imageUrl}
          style={{ opacity: showImage ? 1 : 0 }}
          unoptimized
          width={20}
        />
      )}
    </div>
  );
}

function SourceSyncIcon(props: { icon: SourceSyncIcon }): React.ReactElement {
  if (props.icon === "loader") {
    return <Loader2 size={12} className="shrink-0 animate-spin" />;
  }
  if (props.icon === "check") {
    return <CheckCircle2 size={12} className="shrink-0" />;
  }
  if (props.icon === "x") {
    return <XCircle size={12} className="shrink-0" />;
  }
  return <AlertTriangle size={12} className="shrink-0" />;
}

function Row(props: { label: string; value: string }): React.ReactElement {
  return (
    <div className="flex min-w-0 items-start gap-3">
      <div className="w-[110px] shrink-0 text-[12px] text-[#46507A]">{props.label}</div>
      <div className="min-w-0 break-words text-[13px] text-[#000E38]">{props.value}</div>
    </div>
  );
}

function ReviewQueueScreen(props: { setView: (view: View) => void }): React.ReactElement {
  const [filter, setFilter] = useState("all");
  const items = useMemo(
    () => [
      {
        title: "Handle customer refund request",
        id: "customer_ops.refunds.handle_refund_request",
        state: "conflict_detected",
        label: "Conflict detected",
        risk: "high",
        owner: "Support Ops Lead",
        detail: "Notion Refund Policy says >$1 needs approval. Slack #billing note says $500.",
      },
      {
        title: "Pricing exception request",
        id: "customer_ops.pricing.exception_request",
        state: "stale",
        label: "Stale",
        risk: "high",
        owner: "Billing Lead",
        detail: "Approved source document was updated. Skill marked stale until evidence is re-validated.",
      },
      {
        title: "Technical handoff to engineering / product",
        id: "customer_ops.handoff.technical_handoff",
        state: "needs_owner",
        label: "Needs owner",
        risk: "medium",
        owner: "—",
        detail: "Candidate skill discovered from Linear handoff patterns. Assign an owner to proceed.",
      },
      {
        title: "De-escalate angry customer message",
        id: "customer_ops.support.angry_customer_template",
        state: "needs_evidence",
        label: "Needs evidence",
        risk: "medium",
        owner: "CX Manager",
        detail: "Two decision rules lack citations. No citation, no approval.",
      },
    ],
    [],
  );
  const filtered = filter === "all" ? items : items.filter((item) => item.state === filter);
  return (
    <section className="mx-auto max-w-[1200px] px-10 py-8">
      <ScreenHeader
        title="Review Skills"
        subtitle="Candidate and stale skills awaiting human review. Drafts are not retrievable by agents."
        action={<button type="button" className="inline-flex items-center gap-2 rounded-lg border border-[#E7E2F5] bg-white px-3 py-2 text-[13px]"><Filter size={14} /> Filter</button>}
      />
      <div className="mb-4 flex flex-wrap gap-2">
        {[
          ["all", "All"],
          ["conflict_detected", "Conflicts"],
          ["stale", "Stale"],
          ["needs_owner", "Needs owner"],
          ["needs_evidence", "Needs evidence"],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setFilter(id)}
            className="rounded-full border px-3 py-1.5 text-[12px]"
            style={{
              background: filter === id ? "#000E38" : "#FFFFFF",
              borderColor: filter === id ? "#000E38" : "#E7E2F5",
              color: filter === id ? "#FFFFFF" : "#46507A",
            }}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="overflow-hidden rounded-2xl border border-[#E7E2F5] bg-white">
        {filtered.map((item, index) => (
          <div key={item.id} className="flex items-start gap-4 px-5 py-4" style={{ borderBottom: index === filtered.length - 1 ? "none" : "1px solid #F1ECFE" }}>
            <div className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-[#FEF2F2] text-[#9F1239]">
              {item.state === "needs_owner" ? <UserPlus size={16} /> : item.state === "needs_evidence" ? <FileQuestion size={16} /> : <AlertTriangle size={16} />}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[14px] font-medium">{item.title}</span>
                <Badge tone={item.state === "conflict_detected" ? "danger" : "warning"} dot={false}>{item.label}</Badge>
                <RiskBadge risk={item.risk as "medium" | "high"} />
              </div>
              <div className="mt-1 text-[11px] text-[#46507A]"><code>{item.id}</code> · Customer Operations · Owner: {item.owner}</div>
              <div className="mt-1.5 text-[13px] text-[#46507A]">{item.detail}</div>
            </div>
            <button
              type="button"
              onClick={() => props.setView("review")}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-[#000E38] px-3 py-2 text-[13px] text-white"
            >
              {item.state === "conflict_detected" ? "Open review" : "Review"}
              <ArrowRight size={13} />
            </button>
          </div>
        ))}
      </div>
      <div className="mt-6 flex items-center gap-3 rounded-xl border border-[#D8CAFD] bg-[#F1ECFE] p-4 text-[#3D2E7C]">
        <AlertTriangle size={16} />
        <div className="text-[13px]">No citation, no approval. Approval is blocked until every decision rule is backed by fresh, authorized evidence.</div>
      </div>
    </section>
  );
}

function SkillReviewScreen(props: {
  approved: boolean;
  conflictResolved: boolean;
  setConflictResolved: (resolved: boolean) => void;
  setView: (view: View) => void;
  onApprove: () => void;
}): React.ReactElement {
  const [tab, setTab] = useState<"yaml" | "procedure" | "evidence" | "tests">("yaml");
  const [modalOpen, setModalOpen] = useState(false);
  const canApprove = props.conflictResolved && !props.approved;
  return (
    <section className="mx-auto max-w-[1280px] px-10 py-6">
      <button type="button" onClick={() => props.setView("review-queue")} className="mb-4 inline-flex items-center gap-1.5 text-[13px] text-[#46507A]">
        <ArrowLeft size={14} /> Back to Review Skills
      </button>
      <div className="mb-6 rounded-2xl border border-[#E7E2F5] bg-white p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="mb-2 flex flex-wrap gap-2">
              <SkillStatusBadge status={props.approved ? "approved" : "conflict_detected"} />
              <RiskBadge risk="high" />
              <Badge tone="lavender" dot={false}>Confidence 0.86</Badge>
              <Badge tone="muted" dot={false}>Freshness: review every 30 days</Badge>
            </div>
            <h1 className="m-0 text-[22px] font-semibold">Handle customer refund request</h1>
            <div className="mt-1.5 text-[12px] text-[#46507A]">
              <code>customer_ops.refunds.handle_refund_request</code> · Domain: Customer Operations · Version: {props.approved ? "v1" : "draft"}
            </div>
          </div>
          <div className="flex flex-wrap justify-end gap-2">
            <ActionButton icon={<Save size={14} />} label="Save draft" tone="neutral" />
            <ActionButton icon={<FileQuestion size={14} />} label="Request more evidence" tone="neutral" />
            <ActionButton icon={<XCircle size={14} />} label="Reject" tone="danger" />
            <button
              type="button"
              disabled={!canApprove}
              onClick={() => {
                props.onApprove();
                setModalOpen(true);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-[13px] text-white disabled:opacity-50"
              style={{ background: canApprove ? "#000E38" : "#46507A" }}
            >
              <CheckCircle2 size={14} /> Approve v1
            </button>
          </div>
        </div>
      </div>
      <div className="mb-6 rounded-2xl border p-5" style={{ borderColor: props.conflictResolved ? "#A7F3D0" : "#FECACA", background: props.conflictResolved ? "#ECFDF5" : "#FEF2F2" }}>
        <div className="flex items-start gap-3">
          {props.conflictResolved ? <CheckCircle2 size={18} color="#047857" /> : <AlertTriangle size={18} color="#9F1239" />}
          <div className="flex-1">
            <div className="text-[14px] font-medium" style={{ color: props.conflictResolved ? "#065F46" : "#9F1239" }}>
              {props.conflictResolved ? "Conflict resolved · Docs override Slack." : "Conflict detected: refund threshold disagreement"}
            </div>
            <div className="mt-1 text-[12px] text-[#46507A]">
              Notion <strong>Refund Policy</strong> says refunds above <code>$1</code> require manager approval. A 2024 Slack note in <code>#billing</code> says <code>$500</code>. SkillLayer recommends <strong>Docs override Slack</strong>.
            </div>
            {!props.conflictResolved ? (
              <div className="mt-3 flex flex-wrap gap-2">
                <button type="button" onClick={() => props.setConflictResolved(true)} className="inline-flex items-center gap-1 rounded-md bg-[#000E38] px-3 py-1.5 text-[12px] text-white">
                  Keep doc rule (≥ $1) <CheckCircle2 size={12} />
                </button>
                <button type="button" className="rounded-md border border-[#E7E2F5] bg-white px-3 py-1.5 text-[12px]">Keep Slack rule</button>
                <button type="button" className="rounded-md border border-[#E7E2F5] bg-white px-3 py-1.5 text-[12px]">Override with reason</button>
              </div>
            ) : null}
          </div>
        </div>
      </div>
      <div className="rounded-2xl border border-[#E7E2F5] bg-white">
        <div className="flex gap-1 border-b border-[#E7E2F5] px-2 pt-2">
          {[
            ["yaml", "Skill YAML"],
            ["procedure", "Procedure & rules"],
            ["evidence", "Evidence"],
            ["tests", "Tests"],
          ].map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id as "yaml" | "procedure" | "evidence" | "tests")}
              className="rounded-t-lg px-3 py-2 text-[13px]"
              style={{ background: tab === id ? "#F1ECFE" : "transparent", color: tab === id ? "#3D2E7C" : "#46507A" }}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="p-5">
          {tab === "yaml" ? <YamlPanel /> : null}
          {tab === "procedure" ? <ProcedurePanel /> : null}
          {tab === "evidence" ? <EvidencePanel /> : null}
          {tab === "tests" ? <TestsPanel /> : null}
        </div>
      </div>
      {modalOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30">
          <div className="w-full max-w-md rounded-2xl bg-white p-6">
            <div className="mb-2 flex items-center gap-2">
              <CheckCircle2 size={18} color="#047857" />
              <div className="text-[16px] font-semibold">Approved skill v1 is now available to agents.</div>
            </div>
            <div className="text-[13px] text-[#46507A]">
              <code>customer_ops.refunds.handle_refund_request@1</code> compiled to YAML. Retrieval enabled for approved version only.
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button type="button" onClick={() => setModalOpen(false)} className="rounded-md border border-[#E7E2F5] bg-white px-3 py-1.5 text-[13px]">Close</button>
              <button
                type="button"
                onClick={() => {
                  setModalOpen(false);
                  props.setView("registry");
                }}
                className="rounded-md bg-[#000E38] px-3 py-1.5 text-[13px] text-white"
              >
                View in Skill Registry
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}

function ActionButton(props: {
  icon: React.ReactNode;
  label: string;
  tone: "neutral" | "danger";
}): React.ReactElement {
  return (
    <button
      type="button"
      className="inline-flex items-center gap-1.5 rounded-lg border bg-white px-3 py-2 text-[13px]"
      style={{ borderColor: props.tone === "danger" ? "#FECACA" : "#E7E2F5", color: props.tone === "danger" ? "#9F1239" : "#000E38" }}
    >
      {props.icon}
      {props.label}
    </button>
  );
}

function YamlPanel(): React.ReactElement {
  return (
    <div className="overflow-hidden rounded-lg border border-[#E7E2F5] bg-[#0B1230]">
      <div className="flex items-center justify-between border-b border-white/10 px-3 py-2">
        <div className="flex items-center gap-2 text-[12px] text-[#D8CAFD]">
          <FileText size={12} /> customer_ops.refunds.handle_refund_request.yaml
        </div>
        <span className="text-[11px] text-gray-400">Editable · YAML</span>
      </div>
      <textarea className="skill-yaml min-h-[420px] w-full bg-transparent p-4 text-[12px] leading-6 text-gray-100 outline-none" value={refundYaml} readOnly />
    </div>
  );
}

function ProcedurePanel(): React.ReactElement {
  const steps = [
    ["1", "Confirm customer identity and account ownership.", "crm.read", "ev_refund_policy_doc_001"],
    ["2", "Check account status, invoice history, refund amount, fraud flag, and contract type.", "billing.read", "ev_refund_policy_doc_001"],
    ["3", "Apply decision rules.", "—", "ev_refund_policy_doc_002"],
    ["4", "If approved, issue refund and send customer response using approved template.", "billing.refund.create", "ev_refund_policy_doc_003"],
  ];
  return (
    <div className="flex flex-col gap-3">
      {steps.map((step) => (
        <div key={step[0]} className="flex items-start gap-3 rounded-lg border border-[#E7E2F5] p-3">
          <div className="grid h-6 w-6 place-items-center rounded-full bg-[#F1ECFE] text-[12px] text-[#3D2E7C]">{step[0]}</div>
          <div className="flex-1">
            <div className="text-[13px]">{step[1]}</div>
            <div className="mt-1.5 flex gap-2">
              <Badge tone="lavender" dot={false}>tool: {step[2]}</Badge>
              <Badge tone="muted" dot={false}>{step[3]}</Badge>
            </div>
          </div>
        </div>
      ))}
      <div className="rounded-lg border border-[#E7E2F5] bg-[#F8F7FC] p-3">
        <div className="mb-2 flex items-center gap-2">
          <RiskBadge risk="high" />
          <Badge tone="muted" dot={false}>if</Badge>
          <span className="text-[13px]">refund_amount &gt; $1 OR account is enterprise</span>
        </div>
        <div className="flex items-start gap-2">
          <Badge tone="lavender" dot={false}>then</Badge>
          <span className="text-[13px]">Escalate to support_manager_queue before action.</span>
        </div>
      </div>
    </div>
  );
}

function EvidencePanel(): React.ReactElement {
  const items = [
    ["ev_refund_policy_doc_001", "Notion", "Refund Policy", "current", "Small refunds may be handled by frontline support when no risk flag exists.", FileText],
    ["ev_refund_policy_doc_002", "Notion", "Refund Policy · Manager approval", "current", "Refunds above $1 require manager approval. Enterprise refunds always require approval.", FileText],
    ["ev_slack_refunds_014", "Slack #billing", "Old refund threshold note", "conflicting", "We've been bumping anything > $500 to managers.", MessageSquare],
  ];
  return (
    <div className="flex flex-col gap-3">
      {items.map((item) => {
        const Icon = item[5] as typeof FileText;
        return (
          <div key={item[0] as string} className="flex gap-3 rounded-lg border border-[#E7E2F5] bg-white p-3">
            <div className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-[#F1ECFE] text-[#3D2E7C]">
              <Icon size={14} />
            </div>
            <div className="flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[13px] font-medium">{item[2] as string}</span>
                <Badge tone={item[3] === "current" ? "success" : "danger"} dot={false}>{item[3] as string}</Badge>
                <Badge tone="muted" dot={false}>{item[1] as string}</Badge>
              </div>
              <div className="mt-2 rounded-md border-l-2 border-[#D8CAFD] bg-[#F8F7FC] p-2 text-[12px]">“{item[4] as string}”</div>
              <div className="mt-2 inline-flex items-center gap-1 text-[12px] text-[#3D2E7C]">Open source <ExternalLink size={11} /></div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function TestsPanel(): React.ReactElement {
  return (
    <div className="flex flex-col gap-2">
      {[
        "Small refund, standard account",
        "Refund over threshold blocks without approval",
        "Enterprise account always escalates",
      ].map((name) => (
        <div key={name} className="rounded-lg border border-[#E7E2F5] bg-white p-3">
          <div className="flex items-center gap-2">
            <CheckCircle2 size={14} color="#047857" />
            <span className="text-[13px]">{name}</span>
            <Badge tone="success" dot={false}>Pass</Badge>
          </div>
        </div>
      ))}
    </div>
  );
}

function RegistryScreen(props: {
  error: string | null;
  loading: boolean;
  rows: RegistryRow[];
  setView: (view: View) => void;
  onSave: (id: string, values: EditingSkill, mode: "draft" | "commit") => Promise<boolean>;
}): React.ReactElement {
  const [editing, setEditing] = useState<EditingSkill | null>(null);
  return (
    <section className="mx-auto max-w-[1280px] px-10 py-8">
      <ScreenHeader
        title="Skill Registry"
        subtitle="Approved, versioned, immutable Skills Files. Drafts are not retrievable by agents."
        action={
          <div className="flex items-center gap-2 rounded-lg border border-[#E7E2F5] bg-white px-3 py-2">
            <Search size={14} color="#46507A" />
            <input className="w-[240px] bg-transparent text-[13px] outline-none" placeholder="Search skills, IDs, owners…" />
          </div>
        }
      />
      <div className="overflow-hidden rounded-2xl border border-[#E7E2F5] bg-white">
        <table className="w-full text-[13px]">
          <thead className="bg-[#F8F7FC] text-left text-[12px] text-[#46507A]">
            <tr>
              <th className="border-b border-[#E7E2F5] px-4 py-3" />
              <th className="border-b border-[#E7E2F5] px-4 py-3">Skill</th>
              <th className="border-b border-[#E7E2F5] px-4 py-3">ID</th>
              <th className="border-b border-[#E7E2F5] px-4 py-3">Domain</th>
              <th className="border-b border-[#E7E2F5] px-4 py-3">Version</th>
              <th className="border-b border-[#E7E2F5] px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody>
            {props.loading ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-[#46507A]">
                  Loading skills…
                </td>
              </tr>
            ) : null}
            {!props.loading && props.error ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-[#9F1239]">
                  {props.error}
                </td>
              </tr>
            ) : null}
            {!props.loading && !props.error ? props.rows.map((row) => (
              <tr key={row.id} className="border-b border-[#F1ECFE]">
                <td className="w-[60px] px-4 py-3">
                  <button
                    type="button"
                    title="Edit skill"
                    onClick={() =>
                      setEditing({
                        id: row.id,
                        title: row.title,
                        owner: row.owner,
                        domain: row.domain,
                        yaml: row.compiledYaml,
                      })
                    }
                    className="grid h-7 w-7 place-items-center rounded-md border border-[#E7E2F5] bg-white text-[#3D2E7C]"
                  >
                    <Pencil size={13} />
                  </button>
                </td>
                <td className="px-4 py-3 font-medium">{row.title}</td>
                <td className="px-4 py-3 text-[11px] text-[#46507A]"><code>{row.id}</code></td>
                <td className="px-4 py-3 text-[#46507A]">{row.domain}</td>
                <td className="px-4 py-3">{row.version}</td>
                <td className="px-4 py-3"><SkillStatusBadge status={row.status} /></td>
              </tr>
            )) : null}
          </tbody>
        </table>
      </div>
      <div className="mt-6 grid grid-cols-3 gap-4">
        <RegistryTile title="Compiled YAML" body="Approved skills compile to YAML. Draft and disabled skills are excluded from API surfaces." />
        <RegistryTile title="Retrieval API" body="POST /api/v1/context/retrieve returns matching skill, citations, missing inputs, and deterministic action guidance." />
        <RegistryTile title="Draft safety" body="Drafts are not retrievable by agents. Stale and disabled skills fail closed." />
      </div>
      {editing ? (
        <EditSkillModal
          editing={editing}
          setEditing={setEditing}
          onSave={(mode) => {
            void props.onSave(editing.id, editing, mode).then((saved) => {
              if (saved) {
                setEditing(null);
              }
            });
          }}
        />
      ) : null}
    </section>
  );
}

function RegistryTile(props: { title: string; body: string }): React.ReactElement {
  return (
    <div className="rounded-2xl border border-[#E7E2F5] bg-white p-5">
      <div className="text-[14px] font-medium">{props.title}</div>
      <div className="mt-1.5 text-[12px] text-[#46507A]">{props.body}</div>
    </div>
  );
}

function EditSkillModal(props: {
  editing: EditingSkill;
  setEditing: (editing: EditingSkill | null) => void;
  onSave: (mode: "draft" | "commit") => void;
}): React.ReactElement {
  function updateField(key: keyof EditingSkill, value: string): void {
    props.setEditing({
      ...props.editing,
      [key]: value,
    });
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#000E38]/30">
      <div className="flex max-h-[88vh] w-full max-w-3xl flex-col rounded-2xl border border-[#E7E2F5] bg-white">
        <div className="flex items-center justify-between border-b border-[#E7E2F5] px-6 py-4">
          <div>
            <div className="text-[16px] font-semibold">Edit skill</div>
            <div className="text-[11px] text-[#46507A]"><code>{props.editing.id}</code></div>
          </div>
          <button type="button" aria-label="Close" onClick={() => props.setEditing(null)} className="grid h-8 w-8 place-items-center rounded-md text-[#46507A]">
            <X size={16} />
          </button>
        </div>
        <div className="flex flex-col gap-4 overflow-auto px-6 py-5">
          <div className="grid grid-cols-2 gap-4">
            <Field label="Title" value={props.editing.title} onChange={(value) => updateField("title", value)} />
            <Field label="Owner" value={props.editing.owner} onChange={(value) => updateField("owner", value)} />
            <Field label="Domain" value={props.editing.domain} onChange={(value) => updateField("domain", value)} />
            <label className="flex flex-col gap-1.5">
              <span className="text-[12px] text-[#46507A]">Skill ID</span>
              <input value={props.editing.id} disabled className="rounded-lg border border-[#E7E2F5] bg-[#F8F7FC] px-3 py-2 text-[13px] text-[#46507A]" />
            </label>
          </div>
          <label className="flex flex-col gap-1.5">
            <span className="text-[12px] text-[#46507A]">Skill file (YAML)</span>
            <textarea
              className="skill-yaml min-h-[220px] rounded-lg border border-[#E7E2F5] bg-[#0B1230] p-3 text-[12px] leading-6 text-gray-100 outline-none"
              value={props.editing.yaml}
              onChange={(event) => updateField("yaml", event.target.value)}
            />
          </label>
          <div className="rounded-md bg-[#F1ECFE] p-3 text-[12px] text-[#3D2E7C]">
            Save as Draft makes the skill not retrievable by agents. Save & Commit publishes a new approved version after validation.
          </div>
        </div>
        <div className="flex items-center justify-between border-t border-[#E7E2F5] px-6 py-4">
          <button type="button" onClick={() => props.setEditing(null)} className="inline-flex items-center gap-1.5 rounded-lg border border-[#FECACA] bg-white px-4 py-2 text-[13px] text-[#9F1239]">
            <X size={14} /> Discard
          </button>
          <div className="flex gap-2">
            <button type="button" onClick={() => props.onSave("draft")} className="inline-flex items-center gap-1.5 rounded-lg border border-[#E7E2F5] bg-white px-4 py-2 text-[13px]">
              <Save size={14} /> Save as Draft
            </button>
            <button type="button" onClick={() => props.onSave("commit")} className="inline-flex items-center gap-1.5 rounded-lg bg-[#000E38] px-4 py-2 text-[13px] text-white">
              <GitCommit size={14} /> Save & Commit
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function Field(props: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}): React.ReactElement {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-[12px] text-[#46507A]">{props.label}</span>
      <input
        value={props.value}
        onChange={(event) => props.onChange(event.target.value)}
        className="rounded-lg border border-[#E7E2F5] bg-white px-3 py-2 text-[13px] outline-none"
      />
    </label>
  );
}
