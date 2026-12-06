<script lang="ts">
  import { getContext, onMount, tick } from "svelte";
  import { push } from "svelte-spa-router";
  import { toast } from "svelte-sonner";
  import {
    RiArrowLeftLine,
    RiLoader4Line,
    RiRobot2Line,
    RiSendPlane2Line,
    RiSendPlaneLine,
  } from "remixicon-svelte";

  import * as Avatar from "$lib/components/ui/avatar";
  import * as Bubble from "$lib/components/ui/bubble";
  import { Button } from "$lib/components/ui/button";
  import * as Message from "$lib/components/ui/message";
  import * as Marker from "$lib/components/ui/marker";
  import { Textarea } from "$lib/components/ui/textarea";

  import Error from "@/common/Error.svelte";
  import {
    ApiError,
    CHAT_REQUEST_FAILED_MESSAGE,
    endpoints,
    request,
  } from "@/common/api";
  import type {
    AIChatMessage,
    AIChatRequest,
    AIChatResponse,
    EventRecord,
  } from "@/common/api";
  import { authentication } from "@/common/stores/authentication.svelte";
  import { formatDateTime } from "@/common/utils/datetime";

  // Follow-up prompts offered before the first reply arrives.
  const INITIAL_QUESTIONS: readonly string[] = [
    "几点开始？",
    "在哪个馆？",
    "怎么退票？",
    "推荐什么座位？",
  ];

  // The backend currently accepts at most 10 messages per request (p2-api
  // allows 20); keep the window aligned with the server until D-05 catches up.
  const MAX_REQUEST_MESSAGES = 10;

  interface MessageGroup {
    role: AIChatMessage["role"];
    entries: AIChatMessage[];
  }

  const { params }: { params: Record<string, string> } = $props();

  const eventId = $derived(
    /^[1-9]\d*$/.test(params.id ?? "") ? Number(params.id) : Number.NaN,
  );

  let eventTitle = $state("");
  let eventStartTime = $state("");
  let pageError = $state("");

  // Conversation history lives only in this component; leaving the route
  // discards it and nothing is written to storage.
  let history = $state<AIChatMessage[]>([]);
  let draft = $state("");
  let pending = $state(false);
  let quickQuestions = $state<string[]>([...INITIAL_QUESTIONS]);
  let scrollContainer = $state<HTMLDivElement | null>(null);

  // Mirror the footer's padding trick: measure the stacked blocks and give the
  // message list the leftover height, so the composer rests on the bottom edge
  // even before the conversation is long enough to scroll.
  const contentHeight = getContext<{ readonly value: number }>(
    "seatverse:content-height",
  );
  let topBarHeight = $state(0);
  let listHeight = $state(0);
  let composerHeight = $state(0);
  const listMargin = $derived(
    Math.max(
      0,
      contentHeight.value - topBarHeight - listHeight - composerHeight,
    ),
  );

  const userInitial = $derived(
    authentication.user?.name.charAt(0).toUpperCase() ?? "",
  );
  // Uploaded avatar shown next to the user's turns; "" keeps the initial.
  const userAvatarUrl = $derived(authentication.user?.avatarUrl ?? "");

  // Consecutive messages from the same sender share one Message.Group.
  const messageGroups = $derived.by<MessageGroup[]>(() => {
    const groups: MessageGroup[] = [];
    for (const entry of history) {
      const last = groups[groups.length - 1];
      if (last !== undefined && last.role === entry.role) {
        last.entries.push(entry);
      } else {
        groups.push({ role: entry.role, entries: [entry] });
      }
    }
    return groups;
  });

  function describeError(error: unknown, fallback: string): string {
    return error instanceof ApiError ? error.message : fallback;
  }

  function buildRequestMessages(): AIChatMessage[] {
    const recent = history.slice(-MAX_REQUEST_MESSAGES);
    while (recent.length > 0 && recent[0]?.role === "assistant") {
      recent.shift();
    }
    return recent;
  }

  async function scrollToLatest(): Promise<void> {
    await tick();
    if (scrollContainer !== null) {
      scrollContainer.scrollTop = scrollContainer.scrollHeight;
    }
  }

  function onKeydown(event: KeyboardEvent): void {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) {
      return;
    }
    event.preventDefault();
    void send(draft);
  }

  async function send(content: string): Promise<void> {
    const text = content.trim();
    if (text.length === 0 || text.length > 500 || pending) {
      return;
    }

    history = [...history, { role: "user", content: text }];
    draft = "";
    pending = true;
    void scrollToLatest();

    try {
      const body: AIChatRequest = {
        eventId,
        messages: buildRequestMessages(),
      };
      const reply = await request<AIChatResponse>(endpoints.aiChat(), {
        method: "POST",
        body,
      });
      history = [...history, { role: "assistant", content: reply.reply }];
      if (reply.suggestions.length > 0) {
        quickQuestions = reply.suggestions;
      }
    } catch (requestError: unknown) {
      // Restore the failed turn so the question is never lost.
      history = history.slice(0, -1);
      draft = text;
      toast.error(describeError(requestError, CHAT_REQUEST_FAILED_MESSAGE));
    } finally {
      pending = false;
      void scrollToLatest();
    }
  }

  onMount(() => {
    const id = eventId;
    if (!Number.isSafeInteger(id)) {
      pageError = "活动编号不正确";
      return;
    }
    void (async () => {
      try {
        const result = await request<EventRecord>(endpoints.eventDetail(id));
        if (id === eventId) {
          eventTitle = result.title;
          eventStartTime = result.startTime;
        }
      } catch (requestError: unknown) {
        if (id === eventId) {
          pageError = describeError(requestError, "活动信息加载失败");
        }
      }
    })();
  });
</script>

{#if pageError.length > 0}
  <Error
    title="活动不见了"
    description={pageError}
    backCallback={() => push("/events")}
  />
{:else}
  <div
    bind:clientHeight={topBarHeight}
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
    <p class={["text-sm", "font-semibold"]}>
      {eventTitle}<br />{formatDateTime(eventStartTime)}
    </p>
  </div>

  <div
    class={["p-6", "flex", "flex-col", "gap-4"]}
    bind:this={scrollContainer}
    bind:clientHeight={listHeight}
    style:margin-bottom={`${listMargin}px`}
  >
    <Message.Group>
      <Message.Root align="start">
        <Message.Avatar>
          <Avatar.Root>
            <Avatar.Fallback>
              <RiRobot2Line class={["size-4"]} />
            </Avatar.Fallback>
          </Avatar.Root>
        </Message.Avatar>
        <Message.Content>
          <Bubble.Root variant="muted">
            <Bubble.Content
              >您好！我是您在本场活动中的智能助手，可以帮您查询活动时间、场馆位置和取票退票规则，也能结合座位情况为您推荐座位。有什么想了解的直接问我吧。</Bubble.Content
            >
          </Bubble.Root>
        </Message.Content>
      </Message.Root>
    </Message.Group>
    {#each messageGroups as group, groupIndex (groupIndex)}
      <Message.Group>
        {#each group.entries as entry, entryIndex (entryIndex)}
          <Message.Root align={group.role === "user" ? "end" : "start"}>
            <Message.Avatar>
              <Avatar.Root>
                {#if group.role === "user"}
                  {#if userAvatarUrl}
                    <Avatar.Image src={userAvatarUrl} alt="" />
                  {/if}
                  <Avatar.Fallback>{userInitial}</Avatar.Fallback>
                {:else}
                  <Avatar.Fallback>
                    <RiRobot2Line class={["size-4"]} />
                  </Avatar.Fallback>
                {/if}
              </Avatar.Root>
            </Message.Avatar>
            <Message.Content>
              <Bubble.Root
                variant={group.role === "user" ? "default" : "muted"}
              >
                <Bubble.Content>{entry.content}</Bubble.Content>
              </Bubble.Root>
            </Message.Content>
          </Message.Root>
        {/each}
      </Message.Group>
    {/each}

    {#if pending}
      <Marker.Root role="status">
        <Marker.Content class="shimmer">
          <span class="font-medium">Oliver</span> is typing...
        </Marker.Content>
      </Marker.Root>
    {/if}
  </div>

  <section
    bind:clientHeight={composerHeight}
    class={[
      "sticky",
      "bottom-0",
      "z-9",
      "py-3",
      "flex",
      "flex-col",
      "gap-2",
      "bg-background/80",
      "backdrop-blur-xs",
    ]}
  >
    <div class={["px-6", "flex", "gap-2", "overflow-x-auto"]}>
      {#each quickQuestions as question (question)}
        <Button
          variant="secondary"
          size="sm"
          class={["shrink-0"]}
          disabled={pending}
          onclick={() => {
            void send(question);
          }}
        >
          {question}
        </Button>
      {/each}
    </div>
    <div class={["px-6", "flex", "items-center", "gap-2"]}>
      <Textarea
        bind:value={draft}
        rows={1}
        maxlength={500}
        class={["min-h-9"]}
        aria-label="输入问题"
        disabled={pending}
        onkeydown={onKeydown}
      />
      <Button
        size="icon"
        aria-label="发送"
        title="发送"
        disabled={pending || draft.trim().length === 0}
        onclick={() => {
          void send(draft);
        }}
      >
        {#if pending}
          <RiLoader4Line class={["animate-spin"]} />
        {:else}
          <RiSendPlane2Line />
        {/if}
      </Button>
    </div>
  </section>
{/if}
