<script lang="ts">
  import { onMount, untrack } from "svelte";
  import { toast } from "svelte-sonner";
  import { authentication } from "@/common/stores/authentication.svelte";
  import ErrorState from "@/common/Error.svelte";
  import {
    SeatMapSession,
    loadSeatMap,
    seatMapBlockReason,
    submitBooking,
  } from "@/common/api";
  import { ApiError, endpoints, request } from "@/common/api";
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
  let recommending = $state(false);
  // The latest recommendation is previewed in a drawer; seats are only
  // selected after the user confirms it there.
  let recommendation = $state<AISeatRecommendation | null>(null);
  let recommendOpen = $state(false);
  const disabledReason = $derived(seatMapBlockReason(view, now));

  // Ask the backend for a contiguous block sized to the chosen party size.
  // Only failures toast; a success opens the preview drawer instead.
  async function recommendSeats(count: number): Promise<void> {
    if (!authentication.isLoggedIn) {
      window.dispatchEvent(new CustomEvent("seatverse:login-requested"));
      return;
    }
    if (recommending || view.submitting || view.refreshing) {
      return;
    }
    const blockReason = disabledReason;
    if (blockReason) {
      toast.error(blockReason);
      return;
    }
    const currentEventId = eventId;
    recommending = true;
    try {
      const body: AISeatRecommendationRequest = {
        eventId: currentEventId,
        count: Math.min(6, Math.max(1, count)),
      };
      const result = await request<AISeatRecommendation>(
        endpoints.aiSeatRecommendation(),
        { method: "POST", body },
      );
      if (currentEventId !== eventId) {
        return;
      }
      recommendation = result;
      recommendOpen = true;
    } catch (recommendError: unknown) {
      toast.error(
        recommendError instanceof ApiError
          ? recommendError.message
          : "推荐暂时不可用，请稍后再试",
      );
    } finally {
      recommending = false;
    }
  }

  // Mirror the recommended block into the local selection; the normal confirm
  // flow still performs the real booking checks.
  function applyRecommendation(): void {
    const chosen = recommendation;
    if (!chosen) {
      return;
    }
    const applied = session.selectSeats(
      chosen.seatIds,
      chosen.reason.length > 0 ? chosen.reason : "已选中推荐座位",
    );
    recommendOpen = false;
    if (applied === 0) {
      toast.error("推荐座位刚刚被占用，请刷新座位图后再试");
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
      recommendation = null;
      recommendOpen = false;
      void session.open(id);
    });
    return () => session.dispose();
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
  <!-- Blank while loading; the seat map replaces this branch once ready. -->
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
    {recommending}
    {recommendation}
    bind:recommendOpen
    selectionDisabled={Boolean(disabledReason)}
    onSeatToggle={(id) => session.toggle(id, now)}
    onClear={() => session.clear()}
    onRecommend={(count) => {
      void recommendSeats(count);
    }}
    onApplyRecommendation={applyRecommendation}
    onConfirm={() => {
      void confirmSeats();
    }}
  />
{/if}
