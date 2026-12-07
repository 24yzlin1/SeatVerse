<script lang="ts">
  import { toast } from "svelte-sonner";
  import {
    RiGroupLine,
    RiLoader4Line,
    RiSettings3Line,
    RiTrophyLine,
  } from "remixicon-svelte";

  import * as Avatar from "$lib/components/ui/avatar";
  import { Badge } from "$lib/components/ui/badge";
  import { Button } from "$lib/components/ui/button";
  import * as Drawer from "$lib/components/ui/drawer";
  import { Input } from "$lib/components/ui/input";
  import * as Item from "$lib/components/ui/item";
  import { Label } from "$lib/components/ui/label";
  import { Skeleton } from "$lib/components/ui/skeleton";

  import Error from "@/common/Error.svelte";
  import VisualCard from "@/common/VisualCard.svelte";
  import Description from "@/pages/organizer/components/Description.svelte";
  import NavigationLayout from "@/layout/NavigationLayout.svelte";
  import { ApiError, endpoints, request } from "@/common/api";
  import type { EventLottery } from "@/common/api";
  import { formatDateTime } from "@/common/utils/datetime";

  const { params }: { params: Record<string, string> } = $props();

  const eventId = $derived(
    /^[1-9]\d*$/.test(params.id ?? "") ? Number(params.id) : Number.NaN,
  );

  let lottery = $state<EventLottery | null>(null);
  let loaded = $state(false);
  let pageError = $state("");
  let saving = $state(false);
  let drawing = $state(false);
  let configOpen = $state(false);
  let confirmOpen = $state(false);
  let form = $state({ title: "", prize: "", winnersCount: 1 });

  const isDrawn = $derived(lottery?.status === "drawn");
  const eligibleCount = $derived(lottery?.eligibleCount ?? 0);
  const winnerCount = $derived(lottery?.winnersCount ?? form.winnersCount);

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
      const record = await request<EventLottery | null>(
        endpoints.eventLottery(currentEventId),
      );
      lottery = record;
      syncForm(record);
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

  function openConfig(): void {
    if (isDrawn) {
      return;
    }
    syncForm(lottery);
    configOpen = true;
  }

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
      configOpen = false;
      toast.success("抽奖配置已保存");
    } catch (requestError: unknown) {
      toast.error(describeError(requestError, "保存失败，请稍后重试"));
    } finally {
      saving = false;
    }
  }

  function openDrawConfirm(): void {
    if (isDrawn || lottery === null || drawing) {
      return;
    }
    if (eligibleCount < lottery.winnersCount) {
      toast.error("参与人数不足，暂不能开奖");
      return;
    }
    confirmOpen = true;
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

{#if !Number.isSafeInteger(eventId)}
  <Error description="无效的活动 ID" />
{:else if pageError.length > 0}
  <Error description={pageError} />
{:else if !loaded}
  <div class={["px-6", "py-4"]}>
    <div
      class={["rounded-2xl", "bg-muted", "p-6", "flex", "flex-col", "gap-4"]}
    >
      <div class={["flex", "items-center", "gap-2"]}>
        <Skeleton class={["size-8", "rounded-lg"]} />
        <Skeleton class={["h-4", "w-24", "rounded-md"]} />
      </div>
      <Skeleton class={["mx-auto", "size-48", "rounded-full"]} />
      {#each Array(2) as _, index (index)}
        <div class={["flex", "items-center", "justify-between", "gap-2"]}>
          <Skeleton class={["h-3", "w-24", "rounded-md"]} />
          <Skeleton class={["h-3", "w-8", "rounded-md"]} />
        </div>
      {/each}
    </div>
  </div>
  <div class={["px-2", "flex", "flex-col", "gap-2"]}>
    {#each Array(3) as _, index (index)}
      <Item.Root variant="muted">
        <Item.Media class={["size-8"]}>
          <Skeleton class={["size-8", "rounded-lg"]} />
        </Item.Media>
        <Item.Content class={["gap-2"]}>
          <Skeleton class={["h-4", "w-32", "rounded-md"]} />
          <Skeleton class={["h-4", "w-48", "rounded-md"]} />
        </Item.Content>
      </Item.Root>
    {/each}
  </div>
  <section
    class={["h-14", "px-6", "flex", "items-center", "justify-between", "gap-4"]}
  >
    <Skeleton class={["size-9", "rounded-lg"]} />
    <Skeleton class={["h-9", "w-28", "rounded-lg"]} />
  </section>
{:else}
  <NavigationLayout {panel} {body} />

  {#snippet panel()}
    <Description category="lottery" />
  {/snippet}

  {#snippet body()}
    <div class={["px-6", "py-4"]}>
      <VisualCard
        type="pie"
        title="参与情况"
        icon={RiGroupLine}
        data={[
          {
            label: isDrawn ? "已中奖" : "计划中奖",
            value: lottery === null ? "-" : winnerCount,
          },
          {
            label: "未中奖",
            value:
              lottery === null ? "-" : Math.max(0, eligibleCount - winnerCount),
          },
        ]}
        options={{
          note: lottery === null ? "-" : eligibleCount,
          noteDescription: "参与人数",
        }}
      />
    </div>

    {#if isDrawn && lottery}
      <div class={["px-2", "flex", "flex-col", "gap-2"]}>
        <h2 class={["px-4", "text-sm", "font-medium"]}>中奖名单</h2>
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
      aria-label="抽奖操作"
    >
      <Button
        variant="secondary"
        size="icon"
        aria-label="设置抽奖信息"
        title="设置抽奖信息"
        disabled={isDrawn || saving || drawing}
        onclick={openConfig}
      >
        <RiSettings3Line />
      </Button>
      <Button
        aria-busy={drawing}
        disabled={isDrawn || lottery === null || saving || drawing}
        onclick={openDrawConfirm}
      >
        {#if drawing}
          <RiLoader4Line data-icon="inline-start" class={["animate-spin"]} />
        {:else}
          <RiTrophyLine data-icon="inline-start" />
        {/if}
        立即抽奖
      </Button>
    </section>
  {/snippet}
{/if}

<Drawer.Root bind:open={configOpen}>
  <Drawer.Content class={["px-8", "h-[67vh]"]}>
    <Drawer.Title class={["px-4", "py-8"]}>设置抽奖</Drawer.Title>
    <div class={["h-full", "px-4"]}>
      <div class={["flex", "flex-col", "gap-3", "w-full"]}>
        <div class={["flex", "flex-col", "gap-3"]}>
          <Label for="lottery-title">抽奖标题</Label>
          <Input
            id="lottery-title"
            bind:value={form.title}
            maxlength={50}
            disabled={saving}
            placeholder="例如：现场抽奖"
          />
        </div>
        <div class={["flex", "flex-col", "gap-3"]}>
          <Label for="lottery-prize">奖品描述</Label>
          <Input
            id="lottery-prize"
            bind:value={form.prize}
            maxlength={100}
            disabled={saving}
            placeholder="例如：定制帆布袋 × 3"
          />
        </div>
        <div class={["flex", "flex-col", "gap-3"]}>
          <Label for="lottery-winners">中奖人数</Label>
          <Input
            id="lottery-winners"
            type="number"
            min={1}
            max={50}
            bind:value={form.winnersCount}
            disabled={saving}
          />
        </div>
      </div>
    </div>
    <Drawer.Footer class={["px-4", "py-8"]}>
      <Button
        disabled={saving}
        onclick={() => {
          void saveLottery();
        }}
      >
        {#if saving}
          <RiLoader4Line class={["animate-spin"]} />
        {/if}
        保存
      </Button>
    </Drawer.Footer>
  </Drawer.Content>
</Drawer.Root>

<Drawer.Root bind:open={confirmOpen}>
  <Drawer.Content class={["px-8", "h-[45vh]", "flex", "flex-col"]}>
    <Drawer.Title class={["px-4", "py-8"]}>确认开奖</Drawer.Title>
    <p class={["px-4", "text-sm", "text-muted-foreground"]}>
      开奖后名单不可修改，也不支持重新开奖。将从 {eligibleCount} 位参与者中抽出
      {winnerCount} 位。
    </p>
    <Drawer.Footer class={["px-4", "py-8", "flex-row", "gap-2"]}>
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
          <RiLoader4Line data-icon="inline-start" class={["animate-spin"]} />
        {/if}
        确认开奖
      </Button>
    </Drawer.Footer>
  </Drawer.Content>
</Drawer.Root>
