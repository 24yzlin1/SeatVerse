<script lang="ts">
  import { onMount, tick } from "svelte";
  import { push } from "svelte-spa-router";
  import { toast } from "svelte-sonner";
  import {
    RiArrowLeftLine,
    RiRobot2Line,
    RiSendPlaneLine,
  } from "remixicon-svelte";

  import * as Avatar from "$lib/components/ui/avatar";
  import * as Bubble from "$lib/components/ui/bubble";
  import { Button } from "$lib/components/ui/button";
  import * as Message from "$lib/components/ui/message";
  import { Skeleton } from "$lib/components/ui/skeleton";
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

  const backTarget = $derived(
    Number.isSafeInteger(eventId) ? `/events/${eventId}` : "/events",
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

  const userInitial = $derived(
    authentication.user?.name.charAt(0).toUpperCase() ?? "",
  );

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
  <div class={["flex", "flex-col", "h-[calc(100dvh-7.75rem)]"]}>
    <header class={["shrink-0", "px-6", "py-4", "flex", "items-center", "gap-3"]}>
      <Button
        variant="secondary"
        size="icon"
        aria-label="返回"
        title="返回"
        onclick={() => push(backTarget)}
      >
        <RiArrowLeftLine />
      </Button>
      <div class={["flex", "min-w-0", "flex-col", "gap-1"]}>
        <h1 class={["text-lg", "font-semibold"]}>AI 助手</h1>
        {#if eventTitle.length > 0}
          <p class={["text-sm", "text-muted-foreground", "line-clamp-1"]}>
            {eventTitle} · {formatDateTime(eventStartTime)}
          </p>
        {/if}
      </div>
    </header>

    <div
      bind:this={scrollContainer}
      class={[
        "flex-1",
        "min-h-0",
        "overflow-y-auto",
        "px-6",
        "flex",
        "flex-col",
        "gap-4",
      ]}
    >
      {#each messageGroups as group, groupIndex (groupIndex)}
        <Message.Group>
          {#each group.entries as entry, entryIndex (entryIndex)}
            <Message.Root align={group.role === "user" ? "end" : "start"}>
              <Message.Avatar>
                <Avatar.Root size="sm">
                  {#if group.role === "user"}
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
        <Message.Root align="start">
          <Message.Avatar>
            <Avatar.Root size="sm">
              <Avatar.Fallback>
                <RiRobot2Line class={["size-4"]} />
              </Avatar.Fallback>
            </Avatar.Root>
          </Message.Avatar>
          <Message.Content>
            <Skeleton class={["h-10", "w-48", "rounded-3xl"]} />
          </Message.Content>
        </Message.Root>
      {/if}
    </div>

    <div
      class={[
        "shrink-0",
        "px-6",
        "py-3",
        "flex",
        "flex-col",
        "gap-2",
        "bg-background/80",
        "backdrop-blur-xs",
      ]}
    >
      <div class={["flex", "gap-2", "overflow-x-auto"]}>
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
      <div class={["flex", "items-end", "gap-2"]}>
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
          <RiSendPlaneLine />
        </Button>
      </div>
    </div>
  </div>
{/if}
