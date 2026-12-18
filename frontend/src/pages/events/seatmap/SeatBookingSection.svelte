<script lang="ts">
  import {
    RiBox3Line,
    RiCheckLine,
    RiCloseCircleLine,
    RiEraserLine,
    RiLoader4Line,
    RiSparkling2Line,
  } from "remixicon-svelte";

  import * as Item from "$lib/components/ui/item";
  import * as Drawer from "$lib/components/ui/drawer";
  import { Button } from "$lib/components/ui/button";
  import { Checkbox } from "$lib/components/ui/checkbox";
  import { Label } from "$lib/components/ui/label";
  import { Skeleton } from "$lib/components/ui/skeleton";
  import { Textarea } from "$lib/components/ui/textarea";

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
    AISeatRecommendationRequest,
    SeatId,
    SeatMapData,
    SelectedSeatIds,
    SeatPreferences,
    StaticSeat,
  } from "@/common/api";
  import { Slider } from "@/lib/components/ui/slider";

  // Presentation-only seat booking view. All requests and selection state
  // live in the `SeatBooking` container; this component renders the flat
  // plan or the 3D panorama plus the action buttons.
  const {
    data,
    selectedSeatIds,
    refreshing,
    submitting,
    recommendationPhase,
    recommendation = null,
    recommendOpen,
    selectionDisabled = false,
    confirmDisabled = false,
    onSeatToggle,
    onClear,
    onRecommend,
    onRecommendOpenChange,
    onRecommendationChange,
    onApplyRecommendation,
    onConfirm,
  }: {
    data: SeatMapData;
    selectedSeatIds: SelectedSeatIds;
    refreshing: boolean;
    submitting: boolean;
    recommendationPhase: "idle" | "loading" | "applying";
    recommendation?: AISeatRecommendation | null;
    recommendOpen: boolean;
    selectionDisabled?: boolean;
    confirmDisabled?: boolean;
    onSeatToggle: (seatId: SeatId) => void;
    onClear: () => void;
    onRecommend: (input: Omit<AISeatRecommendationRequest, "eventId">) => void;
    onRecommendOpenChange: (open: boolean) => void;
    onRecommendationChange: () => void;
    onApplyRecommendation: () => void;
    onConfirm: () => void;
  } = $props();

  const componentId = $props.id();
  const countId = `${componentId}-recommendation-count`;
  const noteId = `${componentId}-recommendation-note`;
  const preferenceOptions = [
    { key: "nearFront", label: "靠前排" },
    { key: "aisle", label: "靠过道" },
    { key: "avoidEdges", label: "避开边角" },
  ] as const;
  let recommendCount = $state(1);
  let recommendNote = $state("");
  const preferences = $state<SeatPreferences>({
    nearFront: false,
    aisle: false,
    together: true,
    avoidEdges: true,
  });
  let recommendTrigger = $state<HTMLButtonElement | null>(null);
  const noteTooLong = $derived(Array.from(recommendNote.trim()).length > 100);
  const recommending = $derived(recommendationPhase === "loading");
  const applyingRecommendation = $derived(recommendationPhase === "applying");
  const recommendationDisabled = $derived(
    recommendationPhase !== "idle" ||
      refreshing ||
      submitting ||
      selectionDisabled,
  );

  // Recommendation drawer screen: preference form first, result afterwards.
  let recommendationScreen = $state<"preferences" | "result">("preferences");
  const showRecommendationResult = $derived(
    recommendationScreen === "result" &&
      (recommending || recommendation !== null),
  );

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

  // A completed recommendation swaps the form for the result screen; a failed
  // request falls back to the preference form.
  $effect(() => {
    if (recommendation) {
      recommendationScreen = "result";
    } else if (!recommending && recommendationScreen === "result") {
      recommendationScreen = "preferences";
    }
  });
</script>

<div class={["h-120", "px-6", "py-4"]}>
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
    <Button
      bind:ref={recommendTrigger}
      variant="secondary"
      size="icon"
      aria-label="AI 推荐座位"
      aria-haspopup="dialog"
      aria-expanded={recommendOpen}
      title="AI 推荐座位"
      disabled={submitting}
      onclick={() => onRecommendOpenChange(true)}
    >
      <RiSparkling2Line />
    </Button>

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

<Drawer.Root
  open={recommendOpen}
  onOpenChange={onRecommendOpenChange}
  autoFocus
>
  <Drawer.Content
    class={["h-[67vh]", "px-8", "flex", "flex-col"]}
    onCloseAutoFocus={(event) => {
      event.preventDefault();
      recommendTrigger?.focus();
    }}
  >
    <Drawer.Title class={["px-4", "py-8", "shrink-0"]}>AI 推荐座位</Drawer.Title
    >
    {#if showRecommendationResult}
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
        aria-busy={recommending}
      >
        {#if recommending}
          <div class={["flex", "flex-col", "gap-4"]} aria-hidden="true">
            <div class={["flex", "flex-col", "gap-2"]}>
              <Skeleton class={["h-4", "w-full", "rounded-md"]} />
              <Skeleton class={["h-4", "w-2/3", "rounded-md"]} />
            </div>
            <div class={["flex", "flex-col"]}>
              {#each Array(recommendCount) as _, index (index)}
                <Item.Root class={["p-0"]}>
                  <Item.Content>
                    <Skeleton class={["h-4", "w-24", "rounded-md"]} />
                  </Item.Content>
                </Item.Root>
              {/each}
            </div>
          </div>
        {:else if recommendation}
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
        {/if}
      </div>
      <Drawer.Footer class={["px-4", "py-8", "flex-row", "gap-2"]}>
        <Button
          variant="secondary"
          class={["grow"]}
          disabled={applyingRecommendation}
          onclick={() => {
            recommendationScreen = "preferences";
            onRecommendationChange();
          }}
        >
          返回
        </Button>
        <Button
          class={["grow"]}
          aria-busy={applyingRecommendation}
          disabled={recommending || applyingRecommendation}
          onclick={onApplyRecommendation}
        >
          {#if applyingRecommendation}
            <RiLoader4Line data-icon="inline-start" class={["animate-spin"]} />
          {/if}
          应用
        </Button>
      </Drawer.Footer>
    {:else}
      <form
        class={["flex", "min-h-0", "flex-1", "flex-col"]}
        onsubmit={(event) => {
          event.preventDefault();
          if (!noteTooLong && !recommendationDisabled) {
            recommendationScreen = "result";
            onRecommend({
              count: recommendCount,
              preferences: { ...preferences },
              note: recommendNote,
            });
          }
        }}
      >
        <div
          class={[
            "flex",
            "min-h-0",
            "grow",
            "flex-col",
            "gap-4",
            "overflow-y-auto",
            "px-4",
          ]}
        >
          <div class={["flex", "flex-col", "gap-2"]}>
            <Label for={countId}>人数 {recommendCount} 人</Label>
            <Slider
              id={countId}
              type="single"
              bind:value={recommendCount}
              step={1}
              min={1}
              max={6}
              disabled={applyingRecommendation}
              oninput={() => onRecommendationChange()}
            />
          </div>
          <div class={["flex", "flex-col", "gap-2"]}>
            <Label>座位偏好</Label>
            {#each preferenceOptions as option (option.key)}
              {@const preferenceId = `${componentId}-preference-${option.key}`}
              <div class={["flex", "items-center", "gap-2"]}>
                <Checkbox
                  id={preferenceId}
                  checked={preferences[option.key]}
                  disabled={applyingRecommendation}
                  onCheckedChange={(checked) => {
                    preferences[option.key] = checked === true;
                    onRecommendationChange();
                  }}
                />
                <Label for={preferenceId}>{option.label}</Label>
              </div>
            {/each}
          </div>
          <div class={["flex", "flex-col", "gap-2"]}>
            <Label for={noteId}>备注（可选）</Label>
            <Textarea
              id={noteId}
              bind:value={recommendNote}
              rows={2}
              aria-invalid={noteTooLong}
              aria-describedby={noteTooLong ? `${noteId}-error` : undefined}
              disabled={applyingRecommendation}
              oninput={onRecommendationChange}
            />
            {#if noteTooLong}
              <p id={`${noteId}-error`} class={["text-sm", "text-destructive"]}>
                备注最多 100 个字
              </p>
            {/if}
          </div>
        </div>
        <Drawer.Footer class={["px-4", "py-8"]}>
          <Button
            type="submit"
            class={["w-full"]}
            disabled={recommendationDisabled || noteTooLong}
          >
            开始推荐
          </Button>
        </Drawer.Footer>
      </form>
    {/if}
  </Drawer.Content>
</Drawer.Root>
