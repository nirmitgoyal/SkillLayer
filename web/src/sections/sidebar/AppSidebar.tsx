"use client";

import { useCallback, memo, useMemo, useState, useEffect, useRef } from "react";
import useNotifications from "@/hooks/useNotifications";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useSettingsContext } from "@/providers/SettingsProvider";
import Text from "@/refresh-components/texts/Text";
import { useGitHubConnectStatus } from "@/lib/trustPacket/githubConnect";
import ChatButton from "@/sections/sidebar/ChatButton";
import { DragEndEvent } from "@dnd-kit/core";
import {
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  pointerWithin,
} from "@dnd-kit/core";
import { sortableKeyboardCoordinates } from "@dnd-kit/sortable";
import { useDroppable } from "@dnd-kit/core";
import {
  restrictToFirstScrollableAncestor,
  restrictToVerticalAxis,
} from "@dnd-kit/modifiers";
import SidebarSection from "@/sections/sidebar/SidebarSection";
import useChatSessions from "@/hooks/useChatSessions";
import { useProjects } from "@/lib/hooks/useProjects";
import { useAgents, useCurrentAgent } from "@/lib/agents/hooks";
import ProjectFolderButton from "@/sections/sidebar/ProjectFolderButton";
import CreateProjectModal from "@/components/modals/CreateProjectModal";
import MoveCustomAgentChatModal from "@/components/modals/MoveCustomAgentChatModal";
import { useProjectsContext } from "@/providers/ProjectsContext";
import { removeChatSessionFromProject } from "@/app/app/projects/projectsService";
import type { Project } from "@/app/app/projects/projectsService";
import * as SidebarLayouts from "@/layouts/sidebar-layouts";
import { useSidebarFolded } from "@/layouts/sidebar-layouts";
import { Button as OpalButton } from "@opal/components";
import { cn } from "@opal/utils";
import {
  DRAG_TYPES,
  DEFAULT_PERSONA_ID,
  LOCAL_STORAGE_KEYS,
} from "@/sections/sidebar/constants";
import { FEATURE_FLAGS } from "@/lib/featureFlags";
import { showErrorNotification, handleMoveOperation } from "./sidebarUtils";
import { SidebarTab } from "@opal/components";
import { ChatSession } from "@/app/app/interfaces";
import { useUser } from "@/providers/UserProvider";
import useAppFocus from "@/hooks/useAppFocus";
import { useCreateModal } from "@/refresh-components/contexts/ModalContext";
import { useModalContext } from "@/components/context/ModalContext";
import {
  SvgDevKit,
  SvgEditBig,
  SvgFolderPlus,
  SvgSearchMenu,
  SvgSettings,
  SvgShield,
} from "@opal/icons";
import SidebarTabSkeleton from "@/refresh-components/skeletons/SidebarTabSkeleton";
import BuildModeIntroBackground from "@/app/craft/components/IntroBackground";
import BuildModeIntroContent from "@/app/craft/components/IntroContent";
import { CRAFT_PATH } from "@/app/craft/v1/constants";
import { usePostHog } from "posthog-js/react";
import { track, AnalyticsEvent } from "@/lib/analytics";
import { motion, AnimatePresence } from "motion/react";
import { NotificationType } from "@/lib/notifications/interfaces";
import AccountPopover from "@/sections/sidebar/AccountPopover";
import ChatSearchCommandMenu from "@/sections/sidebar/ChatSearchCommandMenu";
import { useQueryController } from "@/providers/QueryControllerProvider";

const SKELETON_WIDTHS_BASE = ["w-4/5", "w-4/5", "w-3/5"];

function shuffleWidths(): string[] {
  return [...SKELETON_WIDTHS_BASE].sort(() => Math.random() - 0.5);
}

interface RecentsSectionProps {
  chatSessions: ChatSession[];
  hasMore: boolean;
  isLoadingMore: boolean;
  onLoadMore: () => void;
}

function RecentsSection({
  chatSessions,
  hasMore,
  isLoadingMore,
  onLoadMore,
}: RecentsSectionProps) {
  const { setNodeRef, isOver } = useDroppable({
    id: DRAG_TYPES.RECENTS,
    data: {
      type: DRAG_TYPES.RECENTS,
    },
  });

  // Re-shuffle skeleton widths each time loaded session count changes
  const skeletonWidths = useMemo(shuffleWidths, [chatSessions.length]);

  // Sentinel ref for IntersectionObserver-based infinite scroll
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const onLoadMoreRef = useRef(onLoadMore);
  onLoadMoreRef.current = onLoadMore;

  useEffect(() => {
    if (!hasMore || isLoadingMore) return;

    const sentinel = sentinelRef.current;
    if (!sentinel) return;

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) {
          onLoadMoreRef.current();
        }
      },
      { threshold: 0 }
    );

    observer.observe(sentinel);
    return () => observer.disconnect();
  }, [hasMore, isLoadingMore]);

  return (
    <div
      ref={setNodeRef}
      className={cn(
        "transition-colors duration-200 rounded-08 h-full",
        isOver && "bg-background-tint-03"
      )}
    >
      <SidebarSection title="Recents">
        {chatSessions.length === 0 ? (
          <Text as="p" text01 className="px-3">
            Try sending a message! Your chat history will appear here.
          </Text>
        ) : (
          <>
            {chatSessions.map((chatSession) => (
              <ChatButton
                key={chatSession.id}
                chatSession={chatSession}
                draggable
              />
            ))}
            {hasMore &&
              skeletonWidths.map((width, i) => (
                <div
                  key={i}
                  ref={i === 0 ? sentinelRef : undefined}
                  className={cn(
                    "transition-opacity duration-300",
                    isLoadingMore ? "opacity-100" : "opacity-40"
                  )}
                >
                  <SidebarTabSkeleton textWidth={width} />
                </div>
              ))}
          </>
        )}
      </SidebarSection>
    </div>
  );
}

const MemoizedAppSidebarInner = memo(function AppSidebarInner() {
  const folded = useSidebarFolded();
  const router = useRouter();
  const combinedSettings = useSettingsContext();
  const posthog = usePostHog();
  const { newTenantInfo, invitationInfo } = useModalContext();
  const { setAppMode, reset } = useQueryController();
  const { data: githubStatus } = useGitHubConnectStatus();

  // Use SWR hooks for data fetching
  const {
    chatSessions,
    refreshChatSessions,
    isLoading: isLoadingChatSessions,
    hasMore,
    isLoadingMore,
    loadMore,
  } = useChatSessions();
  const {
    projects,
    refreshProjects,
    isLoading: isLoadingProjects,
  } = useProjects();
  const { isLoading: isLoadingAgents } = useAgents();
  const currentAgent = useCurrentAgent();

  // Wait for ALL dynamic data before showing any sections
  const isLoadingDynamicContent =
    isLoadingChatSessions || isLoadingProjects || isLoadingAgents;

  // Still need some context for stateful operations
  const { refreshCurrentProjectDetails, currentProjectId } =
    useProjectsContext();

  // State for custom agent modal
  const [pendingMoveChatSession, setPendingMoveChatSession] =
    useState<ChatSession | null>(null);
  const [pendingMoveProjectId, setPendingMoveProjectId] = useState<
    number | null
  >(null);
  const [showMoveCustomAgentModal, setShowMoveCustomAgentModal] =
    useState(false);

  // Fetch notifications for build mode intro
  const { notifications, refresh: mutateNotifications } = useNotifications();

  // Check if skiLLLayer Craft is enabled via settings (backed by PostHog feature flag)
  // Only explicit true enables the feature; false or undefined = disabled
  const isOnyxCraftEnabled =
    combinedSettings?.settings?.onyx_craft_enabled === true;

  // Find build_mode feature announcement notification (only if skiLLLayer Craft is enabled)
  const buildModeNotification = isOnyxCraftEnabled
    ? notifications?.find(
        (n) =>
          n.notif_type === NotificationType.FEATURE_ANNOUNCEMENT &&
          n.additional_data?.feature === "build_mode" &&
          !n.dismissed
      )
    : undefined;

  // State for intro animation overlay
  const [showIntroAnimation, setShowIntroAnimation] = useState(false);
  // Track if auto-trigger has fired (prevents race condition during dismiss)
  const hasAutoTriggeredRef = useRef(false);

  // Auto-show intro once when there's an undismissed notification
  // Don't show if tenant/invitation modal is open (e.g., "join existing team" modal)
  // Gated by PostHog feature flag: if `craft-animation-disabled` is true (or
  // PostHog is unavailable), skip the auto-show entirely.
  const isCraftAnimationDisabled =
    posthog?.isFeatureEnabled(FEATURE_FLAGS.CRAFT_ANIMATION_DISABLED) ?? true;
  const hasTenantModal = !!(newTenantInfo || invitationInfo);
  useEffect(() => {
    if (
      isOnyxCraftEnabled &&
      buildModeNotification &&
      !hasAutoTriggeredRef.current &&
      !hasTenantModal &&
      !isCraftAnimationDisabled
    ) {
      hasAutoTriggeredRef.current = true;
      setShowIntroAnimation(true);
    }
  }, [
    buildModeNotification,
    isOnyxCraftEnabled,
    hasTenantModal,
    isCraftAnimationDisabled,
  ]);

  // Dismiss the build mode notification
  const dismissBuildModeNotification = useCallback(async () => {
    if (!buildModeNotification) return;
    try {
      await fetch(`/api/notifications/${buildModeNotification.id}/dismiss`, {
        method: "POST",
      });
      mutateNotifications();
    } catch (error) {
      console.error("Error dismissing notification:", error);
    }
  }, [buildModeNotification, mutateNotifications]);

  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: {
        distance: 8,
      },
    }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  );

  // Perform the actual move
  async function performChatMove(
    targetProjectId: number,
    chatSession: ChatSession
  ) {
    try {
      await handleMoveOperation({
        chatSession,
        targetProjectId,
        refreshChatSessions,
        refreshCurrentProjectDetails,
        fetchProjects: refreshProjects,
        currentProjectId,
      });
      const projectRefreshPromise = currentProjectId
        ? refreshCurrentProjectDetails()
        : refreshProjects();
      await Promise.all([refreshChatSessions(), projectRefreshPromise]);
    } catch (error) {
      console.error("Failed to move chat:", error);
      throw error;
    }
  }

  // Handle chat to project drag and drop
  const handleChatProjectDragEnd = useCallback(
    async (event: DragEndEvent) => {
      const { active, over } = event;
      if (!over) return;

      const activeData = active.data.current;
      const overData = over.data.current;

      if (!activeData || !overData) {
        return;
      }

      // Check if we're dragging a chat onto a project
      if (
        activeData?.type === DRAG_TYPES.CHAT &&
        overData?.type === DRAG_TYPES.PROJECT
      ) {
        const chatSession = activeData.chatSession as ChatSession;
        const targetProject = overData.project as Project;
        const sourceProjectId = activeData.projectId;

        // Don't do anything if dropping on the same project
        if (sourceProjectId === targetProject.id) {
          return;
        }

        const hideModal =
          typeof window !== "undefined" &&
          window.localStorage.getItem(
            LOCAL_STORAGE_KEYS.HIDE_MOVE_CUSTOM_AGENT_MODAL
          ) === "true";

        const isChatUsingDefaultAgent =
          chatSession.persona_id === DEFAULT_PERSONA_ID;

        if (!isChatUsingDefaultAgent && !hideModal) {
          setPendingMoveChatSession(chatSession);
          setPendingMoveProjectId(targetProject.id);
          setShowMoveCustomAgentModal(true);
          return;
        }

        try {
          await performChatMove(targetProject.id, chatSession);
        } catch (error) {
          showErrorNotification("Failed to move chat. Please try again.");
        }
      }

      // Check if we're dragging a chat from a project to the Recents section
      if (
        activeData?.type === DRAG_TYPES.CHAT &&
        overData?.type === DRAG_TYPES.RECENTS
      ) {
        const chatSession = activeData.chatSession as ChatSession;
        const sourceProjectId = activeData.projectId;

        // Only remove from project if it was in a project
        if (sourceProjectId) {
          try {
            await removeChatSessionFromProject(chatSession.id);
            const projectRefreshPromise = currentProjectId
              ? refreshCurrentProjectDetails()
              : refreshProjects();
            await Promise.all([refreshChatSessions(), projectRefreshPromise]);
          } catch (error) {
            console.error("Failed to remove chat from project:", error);
          }
        }
      }
    },
    [
      currentProjectId,
      refreshChatSessions,
      refreshCurrentProjectDetails,
      refreshProjects,
    ]
  );

  const { isAdmin, isCurator, user } = useUser();
  const activeSidebarTab = useAppFocus();
  const createProjectModal = useCreateModal();
  const defaultAppMode =
    (user?.preferences?.default_app_mode?.toLowerCase() as "chat" | "search") ??
    "chat";
  const newSessionButton = useMemo(() => {
    const href =
      combinedSettings?.settings?.disable_default_assistant && currentAgent
        ? `/app?agentId=${currentAgent.id}`
        : "/app";
    return (
      <div data-testid="AppSidebar/new-session">
        <SidebarTab
          icon={SvgEditBig}
          folded={folded}
          href={href}
          selected={activeSidebarTab.isNewSession()}
          onClick={() => {
            if (!activeSidebarTab.isNewSession()) return;
            setAppMode(defaultAppMode);
            reset();
          }}
        >
          New Session
        </SidebarTab>
      </div>
    );
  }, [
    folded,
    activeSidebarTab,
    combinedSettings,
    currentAgent,
    defaultAppMode,
  ]);

  const buildButton = useMemo(
    () => (
      <div data-testid="AppSidebar/build">
        <SidebarTab
          icon={SvgDevKit}
          folded={folded}
          href={CRAFT_PATH}
          onClick={() => track(AnalyticsEvent.CLICKED_CRAFT_IN_SIDEBAR)}
        >
          Craft
        </SidebarTab>
      </div>
    ),
    [folded, posthog]
  );

  const searchChatsButton = useMemo(
    () => (
      <ChatSearchCommandMenu
        trigger={
          <SidebarTab icon={SvgSearchMenu} folded={folded}>
            Search Chats
          </SidebarTab>
        }
      />
    ),
    [folded]
  );
  const skilllayerSkillsButton = useMemo(
    () => (
      <div data-testid="AppSidebar/skilllayer-skills">
        <SidebarTab
          icon={SvgShield}
          folded={folded}
          href="/app/skills"
          selected={activeSidebarTab.isSkilllayerSkills()}
        >
          Skills
        </SidebarTab>
        {!folded && (
          <div className="flex flex-col gap-1 pl-8 pr-2 py-1">
            <Text as="p" secondaryBody text03>
              {githubStatus?.connected && githubStatus.target_repo
                ? `Connected to ${githubStatus.target_repo}`
                : "Not connected"}
            </Text>
            <Link href="/admin/skills/github">
              <Text as="span" secondaryAction text03>
                Manage in admin
              </Text>
            </Link>
          </div>
        )}
      </div>
    ),
    [folded, activeSidebarTab, githubStatus]
  );
  const newProjectButton = useMemo(
    () => (
      <SidebarTab
        icon={SvgFolderPlus}
        onClick={() => createProjectModal.toggle(true)}
        selected={createProjectModal.isOpen}
        folded={folded}
        variant={folded ? "sidebar-heavy" : "sidebar-light"}
      >
        New Project
      </SidebarTab>
    ),
    [folded, createProjectModal.toggle, createProjectModal.isOpen]
  );
  const handleShowBuildIntro = useCallback(() => {
    setShowIntroAnimation(true);
  }, []);

  const settingsButton = useMemo(
    () => (
      <div>
        {(isAdmin || isCurator) && (
          <SidebarTab
            href={isCurator ? "/admin/agents" : "/admin/indexing/status"}
            icon={SvgSettings}
            folded={folded}
          >
            {isAdmin ? "Admin Panel" : "Curator Panel"}
          </SidebarTab>
        )}
        <AccountPopover
          folded={folded}
          onShowBuildIntro={
            isOnyxCraftEnabled ? handleShowBuildIntro : undefined
          }
        />
      </div>
    ),
    [folded, isAdmin, isCurator, handleShowBuildIntro, isOnyxCraftEnabled]
  );

  return (
    <>
      <createProjectModal.Provider>
        <CreateProjectModal />
      </createProjectModal.Provider>

      {showMoveCustomAgentModal && (
        <MoveCustomAgentChatModal
          onCancel={() => {
            setShowMoveCustomAgentModal(false);
            setPendingMoveChatSession(null);
            setPendingMoveProjectId(null);
          }}
          onConfirm={async (doNotShowAgain: boolean) => {
            if (doNotShowAgain && typeof window !== "undefined") {
              window.localStorage.setItem(
                LOCAL_STORAGE_KEYS.HIDE_MOVE_CUSTOM_AGENT_MODAL,
                "true"
              );
            }
            const chat = pendingMoveChatSession;
            const target = pendingMoveProjectId;
            setShowMoveCustomAgentModal(false);
            setPendingMoveChatSession(null);
            setPendingMoveProjectId(null);
            if (chat && target != null) {
              try {
                await performChatMove(target, chat);
              } catch (error) {
                showErrorNotification("Failed to move chat. Please try again.");
              }
            }
          }}
        />
      )}

      {/* Intro animation overlay */}
      <AnimatePresence>
        {showIntroAnimation && (
          <motion.div
            className="fixed inset-0 z-9999"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.5 }}
          >
            <BuildModeIntroBackground />
            <BuildModeIntroContent
              onClose={() => {
                setShowIntroAnimation(false);
                dismissBuildModeNotification();
              }}
              onTryBuildMode={() => {
                setShowIntroAnimation(false);
                dismissBuildModeNotification();
                router.push(CRAFT_PATH);
              }}
            />
          </motion.div>
        )}
      </AnimatePresence>

      <SidebarLayouts.Header>
        <div className="flex flex-col">
          {newSessionButton}
          {searchChatsButton}
          {isOnyxCraftEnabled && buildButton}
          {folded && newProjectButton}
        </div>
      </SidebarLayouts.Header>

      <SidebarLayouts.Body scrollKey="app-sidebar">
        {isLoadingDynamicContent ? null : (
          <>
            <SidebarSection title="skiLLLayer">
              {skilllayerSkillsButton}
            </SidebarSection>

            {/* Wrap Projects and Recents in a shared DndContext for chat-to-project drag */}
            <DndContext
              sensors={sensors}
              collisionDetection={pointerWithin}
              modifiers={[
                restrictToFirstScrollableAncestor,
                restrictToVerticalAxis,
              ]}
              onDragEnd={handleChatProjectDragEnd}
            >
              {/* Projects */}
              <SidebarSection
                title="Projects"
                action={
                  <OpalButton
                    icon={SvgFolderPlus}
                    prominence="tertiary"
                    size="sm"
                    tooltip="New Project"
                    onClick={() => createProjectModal.toggle(true)}
                  />
                }
              >
                {projects.map((project) => (
                  <ProjectFolderButton key={project.id} project={project} />
                ))}
                {projects.length === 0 && newProjectButton}
              </SidebarSection>

              {/* Recents */}
              <RecentsSection
                chatSessions={chatSessions}
                hasMore={hasMore}
                isLoadingMore={isLoadingMore}
                onLoadMore={loadMore}
              />
            </DndContext>
          </>
        )}
      </SidebarLayouts.Body>

      <SidebarLayouts.Footer>{settingsButton}</SidebarLayouts.Footer>
    </>
  );
});

export default function AppSidebar() {
  return (
    <SidebarLayouts.Root foldable>
      <MemoizedAppSidebarInner />
    </SidebarLayouts.Root>
  );
}
