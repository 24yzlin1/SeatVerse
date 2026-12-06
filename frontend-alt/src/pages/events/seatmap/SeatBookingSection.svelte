<script lang="ts">
  import {
    RiBox3Line,
    RiCheckLine,
    RiCloseCircleLine,
    RiEraserLine,
    RiFileCheckLine,
    RiLoader4Line,
    RiSparkling2Line,
  } from "remixicon-svelte";

  import * as Item from "$lib/components/ui/item";
  import * as Drawer from "$lib/components/ui/drawer";
  import * as DropdownMenu from "$lib/components/ui/dropdown-menu";
  import { Button } from "$lib/components/ui/button";
  import { Slider } from "@/lib/components/ui/slider";

  import SeatPlan from "./SeatPlan.svelte";
  import SeatScene from "./SeatScene.svelte";
  import SeatViewDrawer from "./SeatViewDrawer.svelte";
  import {
    SEAT_VISUAL_LABEL,
    seatVisualState,
  } from "@/common/utils/seatSelection";
  import { seatLabel } from "@/common/utils/labels";
  import type {
    AISeatRecommendation,
    SeatId,
    SeatMapData,
    SelectedSeatIds,
    StaticSeat,
  } from "@/common/api";

  // Presentation-only seat booking view. All requests and selection state
  // live in the `SeatBooking` container; this component renders the flat
  // plan or the 3D panorama plus the action buttons.
  // `let` is required: a `const` $props() destructure cannot be a bind target.
  let {
    data,
    selectedSeatIds,
    refreshing,
    submitting,
    recommending = false,
    recommendation = null,
    recommendOpen = $bindable(false),
    selectionDisabled = false,
    confirmDisabled = false,
    onSeatToggle,
    onClear,
    onRecommend,
    onApplyRecommendation,
    onConfirm,
  }: {
    data: SeatMapData;
    selectedSeatIds: SelectedSeatIds;
    refreshing: boolean;
    submitting: boolean;
    recommending?: boolean;
    recommendation?: AISeatRecommendation | null;
    recommendOpen?: boolean;
    selectionDisabled?: boolean;
    confirmDisabled?: boolean;
    onSeatToggle: (seatId: SeatId) => void;
    onClear: () => void;
    onRecommend: (count: number) => void;
    onApplyRecommendation: () => void;
    onConfirm: () => void;
  } = $props();

  // Party size requested from the AI recommendation (backend accepts 1-6).
  let recommendCount = $state(1);

  // Pure view state; switching modes never touches the shared selection.
  let immersive = $state(true);
  let resetVersion = $state(0);
  let hoveredSeatId = $state<SeatId | null>(null);
  let seatViewOpen = $state(false);
  // The seat whose perspective the drawer previews; `null` keeps the 3D
  // scene unmounted while the drawer is closed.
  let seatViewSeat = $state<StaticSeat | null>(null);
  const selectedSeats = $derived(
    data.seats
      .filter((seat) => selectedSeatIds.has(seat.id))
      .toSorted((a, b) => a.row - b.row || a.number - b.number),
  );
  const hoveredSeat = $derived(
    data.seats.find((seat) => seat.id === hoveredSeatId),
  );
</script>

<div class={["h-120", "px-6"]}>
  {#if immersive}
    <SeatScene
      seats={data.seats}
      seatStates={data.seatStates}
      {selectedSeatIds}
      disabled={refreshing || submitting || selectionDisabled}
      {onSeatToggle}
      {resetVersion}
      onSeatHover={(id) => (hoveredSeatId = id)}
      onUnavailable={() => {
        immersive = false;
        hoveredSeatId = null;
      }}
    />
  {:else}
    <SeatPlan
      seats={data.seats}
      seatStates={data.seatStates}
      {selectedSeatIds}
      disabled={refreshing || submitting || selectionDisabled}
      {onSeatToggle}
      onSeatHover={(id) => (hoveredSeatId = id)}
    />
  {/if}
</div>
<!-- Selected seat list; tapping a row previews the seat, the trailing icon
removes it from the selection. -->
<div class={["px-2", "flex", "flex-col"]}>
  {#each selectedSeats as seat (seat.id)}
    <Item.Root
      class={["click-link"]}
      onclick={() => {
        seatViewSeat = seat;
        seatViewOpen = true;
      }}
    >
      <Item.Content class={["overflow-hidden"]}>
        <Item.Title class={["line-clamp-1"]}>
          {seatLabel(seat.row, seat.number)}
        </Item.Title>
      </Item.Content>
      <Button
        variant="secondary"
        size="icon"
        aria-label={`删除${seatLabel(seat.row, seat.number)}`}
        title={`删除${seatLabel(seat.row, seat.number)}`}
        disabled={submitting || refreshing}
        onclick={(event) => {
          event.stopPropagation();
          onSeatToggle(seat.id);
        }}
      >
        <RiCloseCircleLine />
      </Button>
    </Item.Root>
  {/each}
</div>
<SeatViewDrawer
  bind:open={seatViewOpen}
  focusSeat={seatViewSeat}
  seats={data.seats}
/>
<p class="sr-only" role="status">
  {#if hoveredSeat}
    {hoveredSeat.label} · {SEAT_VISUAL_LABEL[
      seatVisualState(hoveredSeat.id, data.seatStates, selectedSeatIds)
    ]}
  {/if}
</p>
<section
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
  aria-label="预约确认"
>
  <div class={["flex", "items-center", "gap-2", "shrink-0"]}>
    <DropdownMenu.Root>
      <DropdownMenu.Trigger>
        {#snippet child({ props })}
          <Button
            {...props}
            variant="secondary"
            size="icon"
            aria-label="AI 推荐座位"
            title="AI 推荐座位"
            aria-busy={recommending}
            disabled={recommending ||
              submitting ||
              refreshing ||
              selectionDisabled}
          >
            {#if recommending}
              <RiLoader4Line class="animate-spin" />
            {:else}
              <RiSparkling2Line />
            {/if}
          </Button>
        {/snippet}
      </DropdownMenu.Trigger>
      <DropdownMenu.Content>
        <DropdownMenu.Group>
          <DropdownMenu.Label>推荐 {recommendCount} 个连座</DropdownMenu.Label>
          <div class={["px-3", "py-2", "flex", "flex-col", "gap-2"]}>
            <Slider
              bind:value={recommendCount}
              type="single"
              step={1}
              min={1}
              max={6}
            />
          </div>
          <DropdownMenu.Item
            onSelect={() => onRecommend(recommendCount)}
            disabled={recommending || submitting || refreshing}
          >
            <RiFileCheckLine />开始推荐
          </DropdownMenu.Item>
        </DropdownMenu.Group>
      </DropdownMenu.Content>
    </DropdownMenu.Root>

    <Button
      variant={immersive ? "default" : "secondary"}
      size="icon"
      aria-label={immersive ? "切换到平面选座" : "切换到 3D 选座"}
      title={immersive ? "切换到平面选座" : "切换到 3D 选座"}
      onclick={() => {
        immersive = !immersive;
        resetVersion++;
        hoveredSeatId = null;
      }}
    >
      <RiBox3Line />
    </Button>
    <Button
      variant="secondary"
      size="icon"
      aria-label="清空选择"
      title="清空选择"
      disabled={selectedSeatIds.size === 0 || submitting || refreshing}
      onclick={onClear}
    >
      <RiEraserLine />
    </Button>
  </div>
  <Button
    aria-busy={submitting}
    disabled={selectedSeatIds.size === 0 ||
      submitting ||
      refreshing ||
      confirmDisabled}
    onclick={onConfirm}
  >
    {#if submitting}
      <RiLoader4Line data-icon="inline-start" class="animate-spin" />
      正在提交预约…
    {:else}
      <RiCheckLine data-icon="inline-start" />
      确认预约（{selectedSeats.length} 座）
    {/if}
  </Button>
</section>

<!-- Recommendation preview: the reason and seats are read here, and the
selection only changes after 确认选座. -->
<Drawer.Root bind:open={recommendOpen}>
  <Drawer.Content class={["px-8", "h-[67vh]", "flex", "flex-col"]}>
    <Drawer.Title class={["px-4", "py-6", "shrink-0"]}>AI 推荐座位</Drawer.Title
    >
    {#if recommendation}
      <div
        class={[
          "grow",
          "min-h-0",
          "overflow-y-auto",
          "px-4",
          "flex",
          "flex-col",
          "gap-4",
        ]}
      >
        <p class={["text-sm", "leading-7", "text-muted-foreground"]}>
          {recommendation.reason}
        </p>
        <div class={["flex", "flex-col"]}>
          {#each recommendation.seats as seat (seat.id)}
            <Item.Root class={["p-0"]}>
              <Item.Content>
                <Item.Title>{seatLabel(seat.row, seat.number)}</Item.Title>
              </Item.Content>
            </Item.Root>
          {/each}
        </div>
      </div>
    {/if}
    <Drawer.Footer class={["px-4", "py-6"]}>
      <Button class={["w-full"]} onclick={onApplyRecommendation}>
        确认选座
      </Button>
    </Drawer.Footer>
  </Drawer.Content>
</Drawer.Root>
