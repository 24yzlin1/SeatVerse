<script lang="ts">
  import { getContext, untrack } from "svelte";
  import { toast } from "svelte-sonner";
  import {
    RiDeleteBinLine,
    RiLoader4Line,
    RiSendPlane2Line,
    RiStarFill,
    RiStarLine,
  } from "remixicon-svelte";

  import * as Avatar from "$lib/components/ui/avatar";
  import { Badge } from "$lib/components/ui/badge";
  import * as Bubble from "$lib/components/ui/bubble";
  import { Button } from "$lib/components/ui/button";
  import * as Message from "$lib/components/ui/message";
  import * as DropdownMenu from "$lib/components/ui/dropdown-menu";
  import { Textarea } from "$lib/components/ui/textarea";

  import VisualCard from "@/common/VisualCard.svelte";
  import InfiniteScrollTrigger from "@/common/components/InfiniteScrollTrigger.svelte";
  import { ApiError, endpoints, request } from "@/common/api";
  import type {
    Comment,
    CreateCommentPayload,
    EventRatingSummary,
    Page,
    RateEventPayload,
  } from "@/common/api";
  import { authentication } from "@/common/stores/authentication.svelte";
  import { formatDateTime } from "@/common/utils/datetime";
  import { Slider } from "@/lib/components/ui/slider";

  const PAGE_SIZE = 20;

  const {
    eventId,
    chromeHeight = 0,
  }: { eventId: number; chromeHeight?: number } = $props();

  // Same fill-the-leftover mechanism as the assistant composer: the list gets
  // a bottom margin so the action bar rests on the bottom edge before the
  // discussion is long enough to scroll. `chromeHeight` covers the blocks the
  // page renders above this component (intro card + sticky tab bar).
  const contentHeight = getContext<{ readonly value: number }>(
    "seatverse:content-height",
  );
  let listHeight = $state(0);
  let barHeight = $state(0);
  const listMargin = $derived(
    Math.max(0, contentHeight.value - chromeHeight - listHeight - barHeight),
  );

  let comments = $state<Comment[]>([]);
  let commentPage = $state(0);
  let commentTotal = $state(0);
  let loading = $state(false);
  let commentsError = $state(false);
  let loadErrorReported = false;
  let loadVersion = 0;

  // Rating summary shown as a card above the discussion.
  let ratingLoaded = $state(false);
  let ratingAverage = $state<number | null>(null);
  let ratingCount = $state(0);
  let ratingDistribution = $state<Record<string, number>>({});

  const myUserId = $derived(authentication.user?.id ?? null);

  function initialOf(name: string): string {
    return name.charAt(0).toUpperCase();
  }

  async function loadComments(id: number, page = 1): Promise<void> {
    const version = ++loadVersion;
    loading = true;
    try {
      const result = await request<Page<Comment>>(
        `${endpoints.eventComments(id)}?page=${page}&pageSize=${PAGE_SIZE}`,
      );
      if (version !== loadVersion || id !== eventId) {
        return;
      }
      comments = page === 1 ? result.items : [...comments, ...result.items];
      commentPage = result.page;
      commentTotal = result.total;
      commentsError = false;
      loadErrorReported = false;
    } catch (requestError: unknown) {
      // Comments are not polled, so one toast per failed episode is enough.
      if (version === loadVersion && id === eventId) {
        commentsError = true;
        if (!loadErrorReported) {
          loadErrorReported = true;
          toast.error(
            requestError instanceof ApiError
              ? requestError.message
              : "评论没能加载出来，稍后再试试",
          );
        }
      }
    } finally {
      if (version === loadVersion) {
        loading = false;
      }
    }
  }

  // The summary is public: the card is shown to every visitor, signed in or not.
  async function loadRating(id: number): Promise<void> {
    try {
      const result = await request<EventRatingSummary>(
        endpoints.eventRating(id),
      );
      if (id === eventId) {
        ratingAverage = result.average;
        ratingCount = result.count;
        ratingDistribution = result.distribution;
      }
    } catch {
      // Supplementary data: the card falls back to "-" placeholders.
    } finally {
      if (id === eventId) {
        ratingLoaded = true;
      }
    }
  }

  // Reload from the first page whenever the route id changes.
  $effect(() => {
    const id = eventId;
    untrack(() => {
      comments = [];
      commentPage = 0;
      commentTotal = 0;
      commentsError = false;
      loadErrorReported = false;
      void loadComments(id);
    });
    return () => {
      loadVersion++;
    };
  });

  $effect(() => {
    const id = eventId;
    untrack(() => {
      ratingLoaded = false;
      ratingAverage = null;
      ratingCount = 0;
      ratingDistribution = {};
      void loadRating(id);
    });
  });

  let draft = $state("");
  let score = $state(0);
  let submitting = $state(false);

  function onKeydown(event: KeyboardEvent): void {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) {
      return;
    }
    event.preventDefault();
    void sendComment();
  }

  async function sendComment(): Promise<void> {
    // Signed-out visitors keep their draft and are routed to the login drawer.
    if (!authentication.isLoggedIn) {
      window.dispatchEvent(new CustomEvent("seatverse:login-requested"));
      return;
    }
    const content = draft.trim();
    if (content.length === 0 || content.length > 500 || submitting) {
      return;
    }
    // Stars are optional; when picked they are saved together with the comment.
    const rated = score > 0;
    submitting = true;
    try {
      if (rated) {
        const ratingBody: RateEventPayload = { score };
        const summary = await request<EventRatingSummary>(
          endpoints.eventRating(eventId),
          { method: "PUT", body: ratingBody },
        );
        ratingAverage = summary.average;
        ratingCount = summary.count;
      }
      const body: CreateCommentPayload = { content };
      await request(endpoints.eventComments(eventId), {
        method: "POST",
        body,
      });
      draft = "";
      score = 0;
      toast.success(rated ? "评论和评分已发布" : "评论已发布");
      void loadComments(eventId, 1);
    } catch (requestError: unknown) {
      toast.error(
        requestError instanceof ApiError
          ? requestError.message
          : "评论没能发布，稍后再试试",
      );
    } finally {
      submitting = false;
    }
  }
</script>

<div
  class={["px-6", "py-4", "flex", "flex-col", "gap-4"]}
  bind:clientHeight={listHeight}
  style:margin-bottom={`${listMargin}px`}
>
  <!-- Always rendered, even before the first rating, so the chart never
  collapses; missing counts and the average fall back to "-". -->
  <VisualCard
    type="pie"
    title="活动评分"
    icon={RiStarLine}
    data={[5, 4, 3, 2, 1].map((stars) => ({
      label: `${stars} 星`,
      value: ratingLoaded ? (ratingDistribution[stars.toString()] ?? 0) : "-",
    }))}
    options={{
      note: ratingAverage !== null ? ratingAverage.toFixed(1) : "-",
      noteDescription: ratingLoaded ? `${ratingCount} 人评分` : "-",
    }}
  />

  {#each comments as comment (comment.id)}
    {@const isMine = comment.user.id === myUserId}
    <Message.Group>
      <Message.Root align={isMine ? "end" : "start"}>
        <Message.Avatar>
          <Avatar.Root>
            {#if comment.user.avatarUrl}
              <Avatar.Image src={comment.user.avatarUrl} alt="" />
            {/if}
            <Avatar.Fallback>{initialOf(comment.user.name)}</Avatar.Fallback>
          </Avatar.Root>
        </Message.Avatar>
        <Message.Content>
          <div
            class={[
              "text-xs",
              "text-muted-foreground",
              isMine ? "text-end" : "",
            ]}
          >
            {comment.user.name} · {formatDateTime(comment.createdAt)}
          </div>
          <Bubble.Root variant={isMine ? "default" : "muted"}>
            <Bubble.Content>{comment.content}</Bubble.Content>
          </Bubble.Root>
        </Message.Content>
      </Message.Root>
    </Message.Group>
  {/each}

  <InfiniteScrollTrigger
    hasMore={comments.length < commentTotal && !commentsError}
    {loading}
    onLoadMore={() => {
      void loadComments(eventId, commentPage + 1);
    }}
  />
</div>

<div
  bind:clientHeight={barHeight}
  class={[
    "sticky",
    "bottom-0",
    "z-9",
    "py-3",
    "px-6",
    "flex",
    "items-center",
    "gap-2",
    "bg-background/80",
    "backdrop-blur-xs",
  ]}
>
  <!-- Optional 1-5 stars picked from a popover; sent with the comment. -->
  <DropdownMenu.Root>
    <DropdownMenu.Trigger>
      {#snippet child({ props })}
        <Button
          {...props}
          type="button"
          variant="secondary"
          size="icon"
          class={["relative", "shrink-0"]}
          aria-label="选择评分"
          title="选择评分"
          disabled={submitting}
        >
          {#if score}
            <RiStarFill />
          {:else}
            <RiStarLine />
          {/if}
          {#if score}
            <Badge
              class={[
                "absolute",
                "-top-1.5",
                "-right-1.5",
                "h-4",
                "min-w-4",
                "rounded-full",
                "px-1",
                "text-[10px]",
                "leading-none",
              ]}
            >
              {score}
            </Badge>
          {/if}
        </Button>
      {/snippet}
    </DropdownMenu.Trigger>
    <DropdownMenu.Content>
      <DropdownMenu.Group>
        <div class={["px-3", "py-2", "h-9", "flex", "justify-center"]}>
          <Slider bind:value={score} type="single" step={1} min={0} max={5} />
        </div>
        <DropdownMenu.Item variant="destructive" onclick={() => (score = 0)}
          ><RiDeleteBinLine />清空</DropdownMenu.Item
        >
      </DropdownMenu.Group>
    </DropdownMenu.Content>
  </DropdownMenu.Root>

  <!-- Chat-style composer: Enter sends, Shift+Enter breaks the line. -->
  <Textarea
    bind:value={draft}
    rows={1}
    maxlength={500}
    class={["min-h-9"]}
    placeholder="说点什么…"
    aria-label="评论内容"
    disabled={submitting}
    onkeydown={onKeydown}
  />
  <Button
    size="icon"
    aria-label="发送评论"
    title="发送评论"
    disabled={submitting || draft.trim().length === 0}
    onclick={() => {
      void sendComment();
    }}
  >
    {#if submitting}
      <RiLoader4Line class={["animate-spin"]} />
    {:else}
      <RiSendPlane2Line />
    {/if}
  </Button>
</div>
