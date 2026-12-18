<script lang="ts">
  import { onMount, untrack } from "svelte";
  import { toast } from "svelte-sonner";
  import { authentication } from "@/common/stores/authentication.svelte";
  import ErrorState from "@/common/Error.svelte";
  import { fireConfettiBurst } from "@/common/utils/confetti";
  import { Skeleton } from "$lib/components/ui/skeleton";
  import {
    ApiError,
    RESPONSE_CODE_UNAUTHORIZED,
    SEAT_RECOMMENDATION_FAILED_MESSAGE,
    SeatMapSession,
    loadSeatMap,
    requestSeatRecommendation,
    seatMapBlockReason,
    submitBooking,
  } from "@/common/api";
  import type {
    AISeatRecommendation,
    AISeatRecommendationRequest,
  } from "@/common/api";
  import SeatBookingSection from "@/pages/events/seatmap/SeatBookingSection.svelte";

  const { eventId }: { eventId: number } = $props();
  const session = new SeatMapSession(
    { loadSeatMap, submitBooking },
    (state) => {
      view = state;
    },
  );
  let view = $state.raw(session.state);
  let now = $state(Date.now());
  let recommendationPhase = $state<"idle" | "loading" | "applying">("idle");
  let recommendation = $state.raw<AISeatRecommendation | null>(null);
  let recommendOpen = $state(false);
  let recommendationOperation: AbortController | null = null;
  const disabledReason = $derived(seatMapBlockReason(view, now));

  function clearRecommendation(): void {
    recommendationOperation?.abort();
    recommendationOperation = null;
    recommendationPhase = "idle";
    recommendation = null;
  }

  function setRecommendationOpen(open: boolean): void {
    if (!open) {
      recommendOpen = false;
      clearRecommendation();
      return;
    }
    if (!authentication.isLoggedIn) {
      window.dispatchEvent(new CustomEvent("seatverse:login-requested"));
      return;
    }
    if (disabledReason) {
      toast.error(disabledReason);
      return;
    }
    recommendOpen = true;
  }

  function recommendationIsCurrent(
    operation: AbortController,
    id: number,
    token: string | null,
  ): boolean {
    return (
      recommendationOperation === operation &&
      recommendOpen &&
      eventId === id &&
      authentication.token === token
    );
  }

  function finishRecommendation(operation: AbortController): void {
    if (recommendationOperation === operation) {
      recommendationOperation = null;
      recommendationPhase = "idle";
    }
  }

  async function recommendSeats(
    input: Omit<AISeatRecommendationRequest, "eventId">,
  ): Promise<void> {
    if (
      !recommendOpen ||
      recommendationOperation ||
      view.submitting ||
      disabledReason
    ) {
      return;
    }
    const currentEventId = eventId;
    const token = authentication.token;
    const operation = new AbortController();
    recommendationOperation = operation;
    recommendationPhase = "loading";
    recommendation = null;
    try {
      const result = await requestSeatRecommendation(
        { ...input, eventId: currentEventId },
        operation.signal,
      );
      if (recommendationIsCurrent(operation, currentEventId, token)) {
        recommendation = result;
        fireConfettiBurst();
      }
    } catch (error) {
      if (
        recommendationIsCurrent(operation, currentEventId, token) &&
        !(
          error instanceof ApiError && error.code === RESPONSE_CODE_UNAUTHORIZED
        )
      ) {
        toast.error(
          error instanceof Error
            ? error.message
            : SEAT_RECOMMENDATION_FAILED_MESSAGE,
        );
      }
    } finally {
      finishRecommendation(operation);
    }
  }

  async function applyRecommendation(): Promise<void> {
    const chosen = recommendation;
    if (!chosen || !recommendOpen || recommendationOperation) {
      return;
    }
    const currentEventId = eventId;
    const token = authentication.token;
    const operation = new AbortController();
    recommendationOperation = operation;
    recommendationPhase = "applying";
    try {
      const applied = await session.applyRecommendation(
        chosen.seatIds,
        operation.signal,
      );
      if (!recommendationIsCurrent(operation, currentEventId, token)) {
        return;
      }
      recommendation = null;
      if (applied) {
        setRecommendationOpen(false);
      } else {
        toast.error(
          view.refreshError?.message ?? "当前无法填入这组座位，请重新推荐",
        );
      }
    } finally {
      finishRecommendation(operation);
    }
  }

  async function confirmSeats() {
    if (!authentication.isLoggedIn) {
      toast.error("请先通过右上角账户入口登录，再确认座位");
      return;
    }
    const blockReason = disabledReason;
    if (blockReason) {
      toast.error(blockReason);
      return;
    }
    const currentEventId = eventId;
    const token = authentication.token;
    const confirmation = await session.confirm(now);
    if (
      !confirmation ||
      eventId !== currentEventId ||
      authentication.token !== token
    ) {
      return;
    }
    if ("completed" in confirmation) {
      const success = `预约成功，共 ${confirmation.completed.length} 张票`;
      toast.success(
        confirmation.refreshWarning
          ? `${success}。座位状态暂未更新，请稍后查看。`
          : success,
      );
      window.dispatchEvent(
        new CustomEvent("seatverse:booking-created", {
          detail: { eventId: currentEventId },
        }),
      );
    } else {
      toast.error(confirmation.notice);
    }
  }

  // Failures surface as toasts instead of inline partial error blocks.
  // Consecutive identical poll failures only notify once per episode.
  let reportedRefreshError = "";
  $effect(() => {
    const refreshError = view.refreshError;
    if (refreshError?.notify && refreshError.message !== reportedRefreshError) {
      reportedRefreshError = refreshError.message;
      toast.error(refreshError.message);
    } else if (!refreshError && !view.refreshing) {
      reportedRefreshError = "";
    }
  });

  $effect(() => {
    const id = eventId;
    // Account changes must not inherit choices or a private receipt.
    void authentication.token;
    void authentication.user?.id;
    untrack(() => {
      setRecommendationOpen(false);
      void session.open(id);
    });
    return () => {
      recommendationOperation?.abort();
      recommendationOperation = null;
      session.dispose();
    };
  });

  onMount(() => {
    const update = () => {
      now = Date.now();
      if (
        document.visibilityState === "visible" &&
        view.pageState === "ready" &&
        !view.refreshing &&
        !view.submitting
      ) {
        void session.refresh();
      }
    };
    const clock = window.setInterval(() => {
      now = Date.now();
    }, 1000);
    const poll = window.setInterval(update, 30000);
    window.addEventListener("focus", update);
    document.addEventListener("visibilitychange", update);
    window.addEventListener("seatverse:booking-cancelled", update);
    return () => {
      window.clearInterval(clock);
      window.clearInterval(poll);
      window.removeEventListener("focus", update);
      document.removeEventListener("visibilitychange", update);
      window.removeEventListener("seatverse:booking-cancelled", update);
    };
  });
</script>

{#if view.pageState === "loading"}
  <div class={["h-120", "px-6", "py-4"]}>
    <Skeleton class={["size-full", "rounded-2xl"]} />
  </div>
  <div
    class={[
      "sticky",
      "bottom-0",
      "z-9",
      "h-14",
      "px-6",
      "flex",
      "items-center",
      "justify-between",
      "gap-4",
      "bg-background/80",
      "backdrop-blur-xs",
    ]}
  >
    <div class={["flex", "items-center", "gap-2", "shrink-0"]}>
      {#each Array(3) as _, index (index)}
        <Skeleton class={["size-9", "rounded-4xl"]} />
      {/each}
    </div>
    <Skeleton class={["h-9", "w-40", "rounded-4xl"]} />
  </div>
{:else if view.pageState === "error"}
  <ErrorState
    description={view.loadingError}
    reloadCallback={() => {
      void session.open(eventId);
    }}
  />
{:else if view.data}
  <SeatBookingSection
    data={view.data}
    selectedSeatIds={view.selected}
    refreshing={view.refreshing}
    submitting={view.submitting}
    {recommendationPhase}
    {recommendation}
    {recommendOpen}
    selectionDisabled={Boolean(disabledReason)}
    onSeatToggle={(id) => session.toggle(id, now)}
    onClear={() => session.clear()}
    onRecommendOpenChange={setRecommendationOpen}
    onRecommendationChange={clearRecommendation}
    onRecommend={(input) => void recommendSeats(input)}
    onApplyRecommendation={() => void applyRecommendation()}
    onConfirm={() => {
      void confirmSeats();
    }}
  />
{/if}
