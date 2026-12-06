<script lang="ts">
  import { push } from "svelte-spa-router";
  import { toast } from "svelte-sonner";
  import { RiArrowLeftLine, RiLoader4Line, RiTrophyLine } from "remixicon-svelte";

  import * as Avatar from "$lib/components/ui/avatar";
  import { Badge } from "$lib/components/ui/badge";
  import { Button } from "$lib/components/ui/button";
  import * as Drawer from "$lib/components/ui/drawer";
  import { Input } from "$lib/components/ui/input";
  import * as Item from "$lib/components/ui/item";
  import { Label } from "$lib/components/ui/label";
  import { Skeleton } from "$lib/components/ui/skeleton";

  import Error from "@/common/Error.svelte";
  import Description from "@/pages/organizer/components/Description.svelte";
  import NavigationLayout from "@/layout/NavigationLayout.svelte";
  import { ApiError, endpoints, request } from "@/common/api";
  import type { EventLottery, EventRecord } from "@/common/api";
  import { formatDateTime } from "@/common/utils/datetime";
  import { LOTTERY_STATUS_LABEL } from "@/common/utils/labels";

  const { params }: { params: Record<string, string> } = $props();

  const eventId = $derived(
    /^[1-9]\d*$/.test(params.id ?? "") ? Number(params.id) : Number.NaN,
  );

  let event = $state<EventRecord | null>(null);
  let lottery = $state<EventLottery | null>(null);
  let loaded = $state(false);
  let pageError = $state("");
  let saving = $state(false);
  let drawing = $state(false);
  let confirmOpen = $state(false);
  let form = $state({ title: "", prize: "", winnersCount: 1 });

  const isDrawn = $derived(lottery?.status === "drawn");
  const eligibleCount = $derived(lottery?.eligibleCount ?? 0);
  const cannotDraw = $derived(
    lottery === null || isDrawn || eligibleCount < (lottery?.winnersCount ?? 0),
  );

  function describeError(operationError: unknown, fallback: string): string {
    return operationError instanceof ApiError
      ? operationError.message
      : fallback;
  }

  function syncForm(value: EventLottery | null): void {
    form = {
      title: value?.title ?? "",
      prize: value?.prize ?? "",
      winnersCount: value?.winnersCount ?? 1,
    };
  }

  async function loadLottery(currentEventId: number): Promise<void> {
    try {
      const [eventRecord, lotteryRecord] = await Promise.all([
        request<EventRecord>(endpoints.eventDetail(currentEventId)),
        request<EventLottery | null>(endpoints.eventLottery(currentEventId)),
      ]);
      event = eventRecord;
      lottery = lotteryRecord;
      syncForm(lotteryRecord);
      loaded = true;
    } catch (requestError: unknown) {
      const code = requestError instanceof ApiError ? requestError.code : -1;
      if (code === 403 || code === 404) {
        pageError = describeError(requestError, "无法打开该活动的抽奖");
      } else {
        toast.error(describeError(requestError, "获取抽奖信息失败"));
        loaded = true;
      }
    }
  }

  $effect(() => {
    const currentId = eventId;
    if (!Number.isSafeInteger(currentId)) {
      return;
    }
    void loadLottery(currentId);
  });

  function validForm(): boolean {
    const title = form.title.trim();
    const prize = form.prize.trim();
    if (title.length === 0 || title.length > 50) {
      toast.error("抽奖标题需为 1—50 个字");
      return false;
    }
    if (prize.length === 0 || prize.length > 100) {
      toast.error("奖品描述需为 1—100 个字");
      return false;
    }
    if (
      !Number.isInteger(form.winnersCount) ||
      form.winnersCount < 1 ||
      form.winnersCount > 50
    ) {
      toast.error("中奖人数需为 1—50 的整数");
      return false;
    }
    return true;
  }

  async function saveLottery(): Promise<void> {
    if (!Number.isSafeInteger(eventId) || isDrawn || saving) {
      return;
    }
    if (!validForm()) {
      return;
    }

    saving = true;
    try {
      const saved = await request<EventLottery>(
        endpoints.eventLottery(eventId),
        {
          method: "PUT",
          body: {
            title: form.title.trim(),
            prize: form.prize.trim(),
            winnersCount: form.winnersCount,
          },
        },
      );
      lottery = saved;
      syncForm(saved);
      toast.success("抽奖配置已保存");
    } catch (requestError: unknown) {
      toast.error(describeError(requestError, "保存失败，请稍后重试"));
    } finally {
      saving = false;
    }
  }

  async function drawLottery(): Promise<void> {
    if (!Number.isSafeInteger(eventId) || drawing) {
      return;
    }

    drawing = true;
    try {
      const drawn = await request<EventLottery>(
        endpoints.eventLotteryDraw(eventId),
        { method: "POST" },
      );
      lottery = drawn;
      syncForm(drawn);
      confirmOpen = false;
      toast.success("开奖完成");
    } catch (requestError: unknown) {
      toast.error(describeError(requestError, "开奖失败，请稍后重试"));
      confirmOpen = false;
    } finally {
      drawing = false;
    }
  }
</script>

<NavigationLayout {panel} {body} />

{#snippet panel()}
  <Description category="lottery" />
{/snippet}

{#snippet body()}
  {#if !Number.isSafeInteger(eventId)}
    <Error description="无效的活动 ID" />
  {:else if pageError.length > 0}
    <Error description={pageError} />
  {:else}
    <div
      class={[
        "sticky",
        "top-14",
        "h-14",
        "px-6",
        "flex",
        "items-center",
        "gap-3",
        "bg-background/80",
        "backdrop-blur-xs",
      ]}
    >
      <Button
        size="icon"
        variant="secondary"
        aria-label="返回活动名单"
        title="返回活动名单"
        onclick={() => push(`/organizer/events/${eventId}/bookings`)}
      >
        <RiArrowLeftLine />
      </Button>
      <div class={["min-w-0", "grow"]}>
        <h1 class={["line-clamp-1", "text-base", "font-semibold"]}>
          {event?.title ?? "活动抽奖"}
        </h1>
      </div>
      {#if lottery}
        <Badge variant={isDrawn ? "default" : "secondary"}>
          {LOTTERY_STATUS_LABEL[lottery.status]}
        </Badge>
      {/if}
    </div>

    <div class={["flex", "flex-col", "gap-6", "px-6", "py-6"]}>
      {#if !loaded}
        <Skeleton class={["h-24", "w-full"]} />
        <Skeleton class={["h-64", "w-full"]} />
      {:else}
        <Item.Root variant="muted" class={["justify-between", "gap-4"]}>
          <Item.Media class={["size-8"]}>
            <RiTrophyLine />
          </Item.Media>
          <Item.Content class={["overflow-hidden"]}>
            <Item.Title>参与情况</Item.Title>
            <Item.Description class={["line-clamp-1"]}>
              按预约用户去重，取消的预约不计入
            </Item.Description>
          </Item.Content>
          <div class={["flex", "shrink-0", "gap-6", "text-center"]}>
            <div>
              <div class={["text-2xl", "font-semibold"]}>
                {eligibleCount}
              </div>
              <div class={["text-xs", "text-muted-foreground"]}>参与人数</div>
            </div>
            <div>
              <div class={["text-2xl", "font-semibold"]}>
                {lottery?.winnersCount ?? form.winnersCount}
              </div>
              <div class={["text-xs", "text-muted-foreground"]}>计划中奖</div>
            </div>
          </div>
        </Item.Root>

        <div class={["flex", "flex-col", "gap-4"]}>
          <div class={["flex", "items-center", "justify-between", "gap-3"]}>
            <h2 class={["text-sm", "font-medium"]}>抽奖配置</h2>
            {#if isDrawn}
              <span class={["text-xs", "text-muted-foreground"]}>
                已开奖，配置不可修改
              </span>
            {/if}
          </div>

          <div class={["flex", "flex-col", "gap-2"]}>
            <Label for="lottery-title">抽奖标题</Label>
            <Input
              id="lottery-title"
              bind:value={form.title}
              maxlength={50}
              disabled={saving || isDrawn}
              placeholder="例如：现场抽奖"
            />
          </div>

          <div class={["flex", "flex-col", "gap-2"]}>
            <Label for="lottery-prize">奖品描述</Label>
            <Input
              id="lottery-prize"
              bind:value={form.prize}
              maxlength={100}
              disabled={saving || isDrawn}
              placeholder="例如：定制帆布袋 × 3"
            />
          </div>

          <div class={["flex", "flex-col", "gap-2"]}>
            <Label for="lottery-winners">中奖人数</Label>
            <Input
              id="lottery-winners"
              type="number"
              min={1}
              max={50}
              bind:value={form.winnersCount}
              disabled={saving || isDrawn}
            />
          </div>

          {#if !isDrawn}
            <Button
              class={["self-start"]}
              onclick={() => {
                void saveLottery();
              }}
              disabled={saving}
            >
              {#if saving}
                <RiLoader4Line class={["animate-spin"]} />
              {:else}
                保存配置
              {/if}
            </Button>
          {/if}
        </div>

        {#if lottery && !isDrawn}
          <div class={["flex", "flex-col", "gap-3"]}>
            <Button
              class={["self-start"]}
              onclick={() => (confirmOpen = true)}
              disabled={cannotDraw}
            >
              <RiTrophyLine />
              开始抽奖
            </Button>
            {#if eligibleCount < lottery.winnersCount}
              <p class={["text-xs", "text-muted-foreground"]}>
                参与人数不足，暂不能开奖（{eligibleCount}/
                {lottery.winnersCount}）
              </p>
            {/if}
          </div>
        {/if}

        {#if isDrawn && lottery}
          <div class={["flex", "flex-col", "gap-3"]}>
            <h2 class={["text-sm", "font-medium"]}>中奖名单</h2>
            {#each lottery.winners as winner (winner.userId)}
              <Item.Root variant="muted">
                <Item.Media class={["size-8"]}>
                  <Avatar.Root class={["rounded-lg"]}>
                    <Avatar.Fallback>
                      {winner.userName.charAt(0)}
                    </Avatar.Fallback>
                  </Avatar.Root>
                </Item.Media>
                <Item.Content class={["overflow-hidden"]}>
                  <Item.Title class={["line-clamp-1"]}>
                    {winner.userName}
                  </Item.Title>
                  <Item.Description class={["line-clamp-1"]}>
                    {winner.seatLabel ?? "座位已释放"} ·
                    {formatDateTime(winner.drawnAt)}
                  </Item.Description>
                </Item.Content>
                <Item.Actions>
                  <Badge>中奖</Badge>
                </Item.Actions>
              </Item.Root>
            {/each}
          </div>
        {/if}
      {/if}
    </div>
  {/if}
{/snippet}

<Drawer.Root bind:open={confirmOpen}>
  <Drawer.Content class={["flex", "h-[45vh]", "flex-col", "px-8"]}>
    <Drawer.Title class={["pt-8"]}>确认开奖</Drawer.Title>
    <p class={["pt-4", "text-sm", "text-muted-foreground"]}>
      开奖后名单不可修改，也不支持重新开奖。将从 {eligibleCount} 位参与者中抽出
      {lottery?.winnersCount ?? 0} 位。
    </p>
    <div class={["mt-auto", "flex", "gap-3", "pb-8"]}>
      <Button
        variant="secondary"
        class={["grow"]}
        onclick={() => (confirmOpen = false)}
        disabled={drawing}
      >
        取消
      </Button>
      <Button
        class={["grow"]}
        onclick={() => {
          void drawLottery();
        }}
        disabled={drawing}
      >
        {#if drawing}
          <RiLoader4Line class={["animate-spin"]} />
        {:else}
          确认开奖
        {/if}
      </Button>
    </div>
  </Drawer.Content>
</Drawer.Root>
