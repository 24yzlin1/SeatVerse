<script lang="ts">
  import { onMount, untrack } from "svelte";
  import { push } from "svelte-spa-router";
  import { toast } from "svelte-sonner";
  import {
    RiCalendarLine,
    RiCloseCircleLine,
    RiFlagLine,
    RiGroupLine,
    RiLoader4Line,
    RiMapPinLine,
    RiReceiptLine,
    RiRobot2Line,
    RiUserLine,
  } from "remixicon-svelte";

  import * as Avatar from "$lib/components/ui/avatar";
  import { Badge } from "$lib/components/ui/badge";
  import * as Item from "$lib/components/ui/item";
  import { Skeleton } from "$lib/components/ui/skeleton";
  import * as Tabs from "$lib/components/ui/tabs";

  import Error from "@/common/Error.svelte";
  import VisualCard from "@/common/VisualCard.svelte";
  import InfiniteScrollTrigger from "@/common/components/InfiniteScrollTrigger.svelte";
  import EventComments from "@/pages/events/components/EventComments.svelte";
  import SeatBooking from "@/pages/events/components/SeatBooking.svelte";
  import SeatViewDrawer from "@/pages/events/seatmap/SeatViewDrawer.svelte";
  import { loadSeatMap, loadSeatStatistics } from "@/common/api";
  import { loadBookingWindow } from "@/common/api";
  import { Button } from "$lib/components/ui/button";
  import { ApiError, endpoints, request } from "@/common/api";
  import type {
    Booking,
    EventRecord,
    SeatMapData,
    StaticSeat,
  } from "@/common/api";
  import { authentication } from "@/common/stores/authentication.svelte";
  import { BOOKING_STATUS_LABEL } from "@/common/utils/groupBookings";
  import {
    deriveEventDisplayStatus,
    EVENT_SHORT_STATUS_LABEL,
    seatLabel,
  } from "@/common/utils/labels";
  import { formatDateTime } from "@/common/utils/datetime";
  import { identiconCoverDataUrl } from "@/common/utils/identicon";

  const { params }: { params: Record<string, string> } = $props();

  const eventId = $derived(
    /^[1-9]\d*$/.test(params.id ?? "") ? Number(params.id) : Number.NaN,
  );

  // The route guard also protects the assistant page; prompt for a session
  // first so a signed-out tap never lands on the guard page unexpectedly.
  function openAssistant(): void {
    if (!authentication.isLoggedIn) {
      window.dispatchEvent(new CustomEvent("seatverse:login-requested"));
      return;
    }
    if (Number.isSafeInteger(eventId)) {
      push(`/events/${eventId}/assistant`);
    }
  }

  let error = $state("");

  let detail: EventRecord | null = $state(null);
  let eventBookings: Booking[] | null = $state(null);
  let bookingPage = $state(0);
  let bookingTotal = $state(0);
  let bookingLoading = $state(false);
  let bookingError = $state("");
  let bookingErrorReported = false;
  let cancellingBookingId = $state<number | null>(null);
  let bookingVersion = 0;
  let statisticsVersion = 0;

  // Participation summary computed from the seat states of this event;
  // `null` values render as "-" until the seat data arrives.
  let seatStats: { sold: number; locked: number; available: number } | null =
    $state(null);

  let selectedOption = $state("0");
  // Measured chrome above the comments list (intro card + sticky tab bar); the
  // comments tab fills the rest of the viewport like the assistant page.
  let introHeight = $state(0);
  let tabBarHeight = $state(0);

  // Seat perspective preview for bookings. Booking seats carry no
  // coordinates, so the aggregate seat map is fetched once per event and
  // cached; the drawer previews the booking's first seat.
  let seatMapData: SeatMapData | null = $state(null);
  let previewSeat: StaticSeat | null = $state(null);
  let previewOpen = $state(false);
  let seatMapVersion = 0;

  async function openSeatPreview(booking: Booking) {
    const currentId = eventId;
    if (!Number.isSafeInteger(currentId)) {
      return;
    }
    const version = ++seatMapVersion;
    try {
      const data = seatMapData ?? (await loadSeatMap(currentId));
      if (version !== seatMapVersion || currentId !== eventId) {
        return;
      }
      seatMapData = data;
      previewSeat =
        data.seats.find((seat) => seat.id === booking.seats[0]?.id) ?? null;
      if (previewSeat) {
        previewOpen = true;
      } else {
        toast.error("没有找到这个预约的座位，请刷新后再试");
      }
    } catch {
      if (version === seatMapVersion && currentId === eventId) {
        toast.error("座位视角暂时进不去，稍后再试试");
      }
    }
  }

  let now = $state(Date.now());

  async function loadDetail(currentId: number, signal: AbortSignal) {
    try {
      const result = await request<EventRecord>(
        endpoints.eventDetail(currentId),
        { signal },
      );
      if (currentId === eventId && !signal.aborted) {
        detail = result;
      }
    } catch (requestError: unknown) {
      if (currentId !== eventId || signal.aborted) {
        return;
      }
      error =
        requestError instanceof ApiError
          ? requestError.message
          : "获取活动详情失败";
    }
  }

  async function loadSeatStats(currentId: number) {
    const version = ++statisticsVersion;
    try {
      const result = await loadSeatStatistics(currentId);
      if (currentId === eventId && version === statisticsVersion) {
        seatStats = result;
      }
    } catch {
      if (currentId === eventId && version === statisticsVersion) {
        seatStats = null;
      }
    }
  }

  async function loadBookings(currentId: number, page = 1) {
    const version = ++bookingVersion;
    const userId = authentication.user?.id;
    bookingLoading = true;
    bookingError = "";
    try {
      const result = await loadBookingWindow({ eventId: currentId }, page);
      if (
        version !== bookingVersion ||
        currentId !== eventId ||
        userId !== authentication.user?.id
      ) {
        return;
      }
      eventBookings = result.items;
      bookingPage = result.page;
      bookingTotal = result.total;
      bookingErrorReported = false;
    } catch (requestError: unknown) {
      if (
        version === bookingVersion &&
        currentId === eventId &&
        userId === authentication.user?.id
      ) {
        bookingError =
          requestError instanceof ApiError
            ? requestError.message
            : "预约列表没能更新，稍后再试试";
        // List failures surface as a toast; the 30s poller must not spam,
        // so only the first failure of an episode notifies.
        if (!bookingErrorReported) {
          bookingErrorReported = true;
          toast.error(bookingError);
        }
      }
    } finally {
      if (version === bookingVersion) {
        bookingLoading = false;
      }
    }
  }

  // Cancel a booking from the "My bookings" tab; the global event refreshes
  // bookings, seat statistics and the seat map in one go.
  async function cancelBooking(booking: Booking) {
    if (cancellingBookingId !== null) {
      return;
    }
    cancellingBookingId = booking.id;
    try {
      await request(endpoints.bookingCancel(booking.id), { method: "POST" });
      window.dispatchEvent(
        new CustomEvent("seatverse:booking-cancelled", {
          detail: {
            bookingId: booking.id,
            eventId,
            seatIds: booking.seats.map((seat) => seat.id),
          },
        }),
      );
      toast.success("预约已取消，座位已释放");
    } catch (requestError: unknown) {
      toast.error(
        requestError instanceof ApiError
          ? requestError.message
          : "取消结果未能确认，请刷新预约核对",
      );
    } finally {
      cancellingBookingId = null;
    }
  }

  // Reload the detail whenever the route id changes.
  $effect(() => {
    const currentId = eventId;
    const controller = new AbortController();
    detail = null;
    error = "";
    seatStats = null;
    seatMapData = null;
    previewSeat = null;
    previewOpen = false;
    if (!Number.isSafeInteger(currentId)) {
      error = "无效的活动 ID";
      return;
    }
    untrack(() => {
      void loadDetail(currentId, controller.signal);
      void loadSeatStats(currentId);
    });
    return () => {
      controller.abort();
      statisticsVersion++;
      seatMapVersion++;
    };
  });

  // The booking tab requires a session; load the list as soon as one exists.
  $effect(() => {
    const currentId = eventId;
    const loggedIn = authentication.isLoggedIn;
    const userId = authentication.user?.id;
    untrack(() => {
      eventBookings = null;
      bookingPage = 0;
      bookingTotal = 0;
      bookingError = "";
      bookingLoading = false;
      if (Number.isSafeInteger(currentId) && loggedIn && userId !== undefined) {
        void loadBookings(currentId);
      }
    });
    return () => {
      bookingVersion++;
    };
  });

  onMount(() => {
    const update = () => {
      now = Date.now();
      // Keep bookings and seat availability fresh on long-lived visits; the
      // seat tab has its own poller inside the SeatBooking container.
      if (authentication.isLoggedIn && !bookingLoading) {
        void loadBookings(eventId, Math.max(1, bookingPage));
      }
      void loadSeatStats(eventId);
    };
    const timer = window.setInterval(update, 30000);
    window.addEventListener("seatverse:booking-created", update);
    window.addEventListener("seatverse:booking-cancelled", update);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("seatverse:booking-created", update);
      window.removeEventListener("seatverse:booking-cancelled", update);
    };
  });
</script>

{#if error.length !== 0}
  <Error
    title="活动不见了"
    description={error}
    backCallback={() => push("/events")}
  />
{:else if !detail}
  {@render detailSkeleton()}
{:else}
  {@render introduction()}
  <div
    bind:clientHeight={tabBarHeight}
    class={[
      "z-9",
      "sticky",
      "top-14",
      "h-14",
      "px-6",
      "flex",
      "items-center",
      "gap-4",
      "bg-background/80",
      "backdrop-blur-xs",
    ]}
  >
    <div class={["grow", "overflow-x-scroll", "overflow-y-hidden"]}>
      <Tabs.Root bind:value={selectedOption} class={["w-full"]}>
        <Tabs.List>
          {@const tabOptions = ["详情", "我的预约", "评论", "立即选座"]}
          {#each tabOptions as x, i (x)}
            <Tabs.Trigger value={i.toString()}>{x}</Tabs.Trigger>
          {/each}
        </Tabs.List>
      </Tabs.Root>
    </div>
    <Button
      variant="secondary"
      size="icon"
      aria-label="AI 助手"
      title="AI 助手"
      onclick={openAssistant}
    >
      <RiRobot2Line />
    </Button>
  </div>

  {#if selectedOption === "0"}
    <div class={["px-6", "py-4", "flex", "flex-col", "gap-4"]}>
      <div
        class={[
          "aspect-video",
          "w-full",
          "overflow-hidden",
          "rounded-2xl",
          "bg-muted",
        ]}
      >
        <img
          src={detail.coverUrl ||
            identiconCoverDataUrl(`${detail.id}:${detail.title}`)}
          alt=""
          class={["size-full", "object-cover"]}
        />
      </div>
      <p
        class={[
          "text-sm",
          "leading-7",
          "text-muted-foreground",
          "whitespace-pre-line",
        ]}
      >
        {detail.description}
      </p>
      <VisualCard
        type="pie"
        title="参与情况"
        icon={RiGroupLine}
        data={[
          { label: "已预约", value: seatStats?.sold ?? "-" },
          { label: "已锁定", value: seatStats?.locked ?? "-" },
          { label: "空位", value: seatStats?.available ?? "-" },
        ]}
        options={{
          note: seatStats?.sold ?? "-",
          noteDescription: "已预约座位",
        }}
      />
    </div>
  {/if}
  {#if selectedOption === "1"}
    <div class={["px-2", "flex", "flex-col"]}>
      {#each eventBookings as booking (booking.id)}
        <!-- Tapping the row previews the seat perspective; the ticket and
          cancel actions stay as icons so they never block the click target. -->
        <Item.Root
          class={["click-link"]}
          onclick={() => {
            void openSeatPreview(booking);
          }}
        >
          <Item.Content class={["overflow-hidden"]}>
            <Item.Title class={["line-clamp-1"]}>
              {booking.seats
                .map((seat) => seatLabel(seat.row, seat.number))
                .join("、")}
            </Item.Title>
            <div class={["flex", "gap-2"]}>
              <Badge
                variant={booking.status === "cancelled"
                  ? "destructive"
                  : "default"}
              >
                {BOOKING_STATUS_LABEL[booking.status]}
              </Badge>
            </div>
          </Item.Content>
          <div class={["flex", "gap-2", "shrink-0"]}>
            <Button
              variant="secondary"
              size="icon"
              aria-label="查看票"
              title="查看票"
              onclick={(event) => {
                event.stopPropagation();
                push(`/bookings/${booking.id}/ticket`);
              }}
            >
              <RiReceiptLine />
            </Button>
            {#if booking.status === "reserved" && detail && now < Date.parse(detail.endTime)}
              <Button
                variant="secondary"
                size="icon"
                aria-label="取消预约"
                title="取消预约"
                disabled={cancellingBookingId !== null}
                onclick={(event) => {
                  event.stopPropagation();
                  void cancelBooking(booking);
                }}
              >
                {#if cancellingBookingId === booking.id}
                  <RiLoader4Line class="animate-spin" />
                {:else}
                  <RiCloseCircleLine />
                {/if}
              </Button>
            {/if}
          </div>
        </Item.Root>
      {/each}
      {#if authentication.isLoggedIn && eventBookings}
        <InfiniteScrollTrigger
          hasMore={eventBookings.length < bookingTotal && !bookingError}
          loading={bookingLoading}
          onLoadMore={() => {
            void loadBookings(eventId, bookingPage + 1);
          }}
        />
      {/if}
    </div>
  {/if}
  {#if selectedOption === "2"}
    <EventComments {eventId} chromeHeight={introHeight + tabBarHeight} />
  {/if}
  {#if selectedOption === "3"}
    <SeatBooking {eventId} />
  {/if}
{/if}

{#snippet introduction()}
  <div class={["pt-4", "px-6"]} bind:clientHeight={introHeight}>
    <Item.Root variant="muted" class={["flex-nowrap", "overflow-hidden"]}>
      <Item.Media variant="image">
        <Avatar.Root size="lg">
          <Avatar.Fallback>
            {detail?.title.charAt(0)}
          </Avatar.Fallback>
        </Avatar.Root>
      </Item.Media>
      <Item.Content>
        <Item.Title>{detail?.title}</Item.Title>
        <div class={["flex", "gap-2"]}>
          {#if detail}
            {@const displayStatus = deriveEventDisplayStatus(detail, now)}
            <Badge
              variant={displayStatus === "published"
                ? "default"
                : "destructive"}
            >
              {EVENT_SHORT_STATUS_LABEL[displayStatus]}
            </Badge>
          {/if}
        </div>
      </Item.Content>
    </Item.Root>
    <div class={["py-4", "flex", "flex-col", "gap-2"]}>
      <Item.Root class={["p-0"]}>
        <Item.Media class={["size-8"]} variant="icon">
          <RiMapPinLine />
        </Item.Media>
        <Item.Content>
          <Item.Title>{detail?.venue.name}</Item.Title>
        </Item.Content>
      </Item.Root>
      <Item.Root class={["p-0"]}>
        <Item.Media class={["size-8"]} variant="icon">
          <RiCalendarLine />
        </Item.Media>
        <Item.Content>
          <Item.Title>
            {detail ? formatDateTime(detail.startTime) : ""}
          </Item.Title>
        </Item.Content>
      </Item.Root>
      <Item.Root class={["p-0"]}>
        <Item.Media class={["size-8"]} variant="icon">
          <RiFlagLine />
        </Item.Media>
        <Item.Content>
          <Item.Title>
            {detail ? formatDateTime(detail.endTime) : ""}
          </Item.Title>
        </Item.Content>
      </Item.Root>
      <Item.Root class={["p-0"]}>
        <Item.Media class={["size-8"]} variant="icon">
          <RiUserLine />
        </Item.Media>
        <Item.Content>
          <Item.Title>{detail?.organizerName}</Item.Title>
        </Item.Content>
      </Item.Root>
    </div>
  </div>
{/snippet}

{#snippet detailSkeleton()}
  <div class={["pt-4", "px-6"]}>
    <Item.Root variant="muted" class={["flex-nowrap", "overflow-hidden"]}>
      <Item.Media variant="image">
        <Skeleton class={["size-10", "rounded-full"]} />
      </Item.Media>
      <Item.Content class={["gap-2"]}>
        <Skeleton class={["h-5", "w-40", "rounded-md"]} />
        <Skeleton class={["h-5", "w-16", "rounded-full"]} />
      </Item.Content>
    </Item.Root>
    <div class={["py-4", "flex", "flex-col", "gap-2"]}>
      {#each Array(4) as _, index (index)}
        <Item.Root class={["p-0"]}>
          <Item.Media class={["size-8"]} variant="icon">
            <Skeleton class={["size-8", "rounded-lg"]} />
          </Item.Media>
          <Item.Content>
            <Skeleton class={["h-4", "w-48", "rounded-md"]} />
          </Item.Content>
        </Item.Root>
      {/each}
    </div>
  </div>
  <div class={["h-14", "px-6", "flex", "items-center", "gap-4"]}>
    <Skeleton class={["h-9", "w-full", "rounded-lg"]} />
    <Skeleton class={["size-9", "rounded-full"]} />
  </div>
  <div class={["px-6", "py-4", "flex", "flex-col", "gap-4"]}>
    <Skeleton class={["aspect-video", "w-full", "rounded-2xl"]} />
    <div class={["flex", "flex-col", "gap-2"]}>
      {#each Array(3) as _, index (index)}
        <Skeleton class={["h-4", "w-full", "rounded-md"]} />
      {/each}
      <Skeleton class={["h-4", "w-2/3", "rounded-md"]} />
    </div>
    <Skeleton class={["h-48", "w-full", "rounded-2xl"]} />
  </div>
{/snippet}

<SeatViewDrawer
  bind:open={previewOpen}
  focusSeat={previewSeat}
  seats={seatMapData?.seats ?? []}
/>
