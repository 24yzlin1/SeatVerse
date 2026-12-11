<script lang="ts">
  import { push } from "svelte-spa-router";

  import * as Avatar from "$lib/components/ui/avatar";
  import Badge from "$lib/components/ui/badge/badge.svelte";
  import Button from "@/lib/components/ui/button/button.svelte";
  import * as Item from "$lib/components/ui/item";
  import { Skeleton } from "$lib/components/ui/skeleton";
  import * as Carousel from "$lib/components/ui/carousel";
  import Autoplay from "embla-carousel-autoplay";
  import { RiArrowRightLine } from "remixicon-svelte";
  import { formatDateTime } from "@/common/utils/datetime";
  import { identiconCoverDataUrl } from "@/common/utils/identicon";
  import {
    deriveEventDisplayStatus,
    EVENT_SHORT_STATUS_LABEL,
  } from "@/common/utils/labels";
  import {
    ApiError,
    endpoints,
    request,
    type EventRecord,
    type Page,
  } from "@/common/api";
  import { untrack } from "svelte";
  import { toast } from "svelte-sonner";

  let error = $state("");

  let now = $state(Date.now());
  let events: EventRecord[] = $state([]);
  let loaded = $state(false);
  let requestVersion = 0;

  async function loadEvents() {
    now = Date.now();
    const version = ++requestVersion;
    try {
      const page = await request<Page<EventRecord>>(
        `${endpoints.events()}?page=1&pageSize=5`,
      );
      if (version !== requestVersion) {
        return;
      }
      events = page.items;
      loaded = true;
    } catch (requestError: unknown) {
      if (version !== requestVersion) {
        return;
      }
      error =
        requestError instanceof ApiError
          ? requestError.message
          : "获取活动列表失败";
      loaded = true;
    }
  }

  // Reload from the API whenever the status tab changes.
  $effect(() => {
    untrack(() => {
      void loadEvents();
    });
    return () => {
      requestVersion++;
    };
  });

  $effect(() => {
    if (error.length === 0) {
      return;
    }

    toast.error(error);
    error = "";
  });

  const bookingSteps = [
    {
      name: "浏览活动",
      description: "在活动列表中找到感兴趣的活动，查看详情与时间安排。",
      code: "1",
    },
    {
      name: "选择座位",
      description: "在座位图中挑选想要的座位，提交后立即锁定名额。",
      code: "2",
    },
    {
      name: "出示电子票",
      description: "预约成功后在我的预约中出示电子票，现场扫码核验入场。",
      code: "3",
    },
  ];
</script>

<div
  class={[
    "flex",
    "flex-col",
    "gap-4",
    "pt-20",
    "text-center",
    "bg-muted",
    "min-h-130",
  ]}
>
  <p
    class={[
      "px-6",
      "text-primary",
      "text-4xl",
      "font-semibold",
      "tracking-tight",
      "text-balance",
      "text-left",
    ]}
  >
    欢迎来到 SeatVerse
  </p>
  <p
    class={[
      "px-6",
      "text-foreground",
      "text-base",
      "text-balance",
      "text-left",
    ]}
  >
    一站式座位预约与电子票平台。浏览校园活动、挑选心仪座位、凭电子票扫码入场，
    每一场活动都能轻松赴约。
  </p>
  <Carousel.Root
    plugins={[
      Autoplay({
        delay: 5000,
      }),
    ]}
  >
    <Carousel.Content>
      {#if !loaded}
        <Carousel.Item>
          <div class={["px-6"]}>
            <div class={["flex", "items-center", "gap-2"]}>
              <Skeleton class={["size-8", "rounded-lg"]} />
              <div class={["flex", "flex-col", "gap-2"]}>
                <Skeleton class={["h-4", "w-40", "rounded-md"]} />
                <Skeleton class={["h-4", "w-24", "rounded-md"]} />
              </div>
            </div>
            <Skeleton
              class={["mt-3", "aspect-video", "w-full", "rounded-2xl"]}
            />
          </div>
        </Carousel.Item>
      {:else}
        {#each events as x (x.id)}
          <Carousel.Item>
            {@const displayStatus = deriveEventDisplayStatus(x, now)}
            {@const cover =
              x.coverUrl || identiconCoverDataUrl(`${x.id}:${x.title}`)}
            <Item.Root
              class={["click-link", "px-6"]}
              onclick={() => push(`/events/${x.id}`)}
            >
              <Item.Media class={["size-8"]}>
                <Avatar.Root class={["rounded-lg"]}>
                  <Avatar.Fallback>
                    {x.title.charAt(0)}
                  </Avatar.Fallback>
                </Avatar.Root>
              </Item.Media>
              <Item.Content class={["overflow-hidden"]}>
                <Item.Title class={["line-clamp-1"]}>
                  {x.title}
                </Item.Title>
                <div class={["flex", "gap-2"]}>
                  <Badge
                    variant={displayStatus === "published"
                      ? "default"
                      : "destructive"}
                  >
                    {EVENT_SHORT_STATUS_LABEL[displayStatus]}
                  </Badge>
                  <Item.Description class={["line-clamp-1"]}>
                    {formatDateTime(x.startTime)} — {formatDateTime(x.endTime)}
                  </Item.Description>
                </div>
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
                    src={cover}
                    alt=""
                    class={["size-full", "object-cover"]}
                  />
                </div>
              </Item.Content>
            </Item.Root>
          </Carousel.Item>
        {/each}
      {/if}
    </Carousel.Content>
  </Carousel.Root>
</div>
<div class={["clip", "content-['']", "block", "h-12", "bg-muted"]}></div>

<div class={["flex", "flex-col", "gap-4", "px-6", "py-8", "text-center"]}>
  <p
    class={[
      "text-primary",
      "text-2xl",
      "font-semibold",
      "tracking-tight",
      "text-balance",
      "text-left",
    ]}
  >
    你的专属座位，一键预约
  </p>
  <p class={["text-foreground", "text-base", "text-balance", "text-left"]}>
    SeatVerse
    提供实时座位图与余座状态，预约成功自动生成电子票，入场时扫码即可完成核验，全程无需排队。
  </p>

  <div class={["flex", "gap-2"]}>
    {#each ["3D 选座", "实时余座", "电子票", "扫码核验"] as badgeLabel (badgeLabel)}
      <Badge variant="secondary">{badgeLabel}</Badge>
    {/each}
  </div>
  <Button class={["w-[50%]"]} size="lg" onclick={() => push("/events")}>
    立即浏览活动
    <RiArrowRightLine />
  </Button>
</div>

<div class={["flex", "flex-col", "gap-2", "py-8"]}>
  <div class={["flex", "flex-col", "gap-4", "px-6", "text-center"]}>
    <p
      class={[
        "text-primary",
        "text-2xl",
        "font-semibold",
        "tracking-tight",
        "text-balance",
        "text-left",
      ]}
    >
      三步完成预约
    </p>
    <p class={["text-foreground", "text-base", "text-balance", "text-left"]}>
      从浏览活动到扫码入场，整个流程一气呵成，简单直观。
    </p>
  </div>
  <div class={["px-2"]}>
    {#each bookingSteps as { name, description, code } (code)}
      <Item.Root class={["click-link"]}>
        <Item.Media class={["size-8"]}>
          <Avatar.Root class="rounded-lg">
            <Avatar.Fallback>{code}</Avatar.Fallback>
          </Avatar.Root>
        </Item.Media>
        <Item.Content>
          <Item.Title class={["line-clamp-1"]}>
            {name}
          </Item.Title>
          <Item.Description class={["line-clamp-1"]}>
            {description}
          </Item.Description>
        </Item.Content>
      </Item.Root>
    {/each}
  </div>
</div>

<style>
  .clip {
    clip-path: polygon(
      0% 60%,
      25% 60%,
      25% 100%,
      60% 100%,
      60% 50%,
      80% 50%,
      80% 0,
      0 0
    );
  }
</style>
