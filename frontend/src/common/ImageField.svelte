<script lang="ts">
  import type { Snippet } from "svelte";
  import { toast } from "svelte-sonner";
  import {
    RiDeleteBinLine,
    RiImageAddLine,
    RiImageEditLine,
    RiImageLine,
    RiLoader4Line,
  } from "remixicon-svelte";

  import * as Avatar from "$lib/components/ui/avatar";
  import { Button } from "$lib/components/ui/button";
  import { Input } from "$lib/components/ui/input";
  import { Label } from "$lib/components/ui/label";

  import {
    ApiError,
    IMAGE_UPLOAD_FAILED_MESSAGE,
    endpoints,
    upload,
  } from "@/common/api";
  import type { UploadResult } from "@/common/api";

  // Image field backed by POST /api/uploads. `value` is the site-relative URL
  // returned by the backend ("" when unset); clearing it only resets the form
  // value because the API has no delete endpoint.
  //
  // Props follow the P2 component contract: `value`, `onchange(url)`, `label`,
  // `aspect` and `disabled`. `trigger` is an optional custom trigger used by
  // callers that already render the image (e.g. the account avatar).
  let {
    id,
    label = "上传图片",
    value = $bindable(""),
    disabled = false,
    aspect = "cover",
    onchange,
    trigger,
  }: {
    id?: string;
    label?: string;
    value?: string;
    disabled?: boolean;
    aspect?: "cover" | "square";
    onchange?: (url: string) => void | Promise<void>;
    trigger?: Snippet<[() => void]>;
  } = $props();

  const fallbackId = $props.id();
  const inputId = $derived(id ?? fallbackId);

  let fileInput = $state<HTMLInputElement | null>(null);
  let uploading = $state(false);

  function openPicker(): void {
    fileInput?.click();
  }

  async function onFileChange(event: Event): Promise<void> {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (file === undefined || uploading) {
      return;
    }
    uploading = true;
    try {
      const result = await upload<UploadResult>(endpoints.uploads(), file);
      value = result.url;
      await onchange?.(result.url);
    } catch (requestError: unknown) {
      toast.error(
        requestError instanceof ApiError
          ? requestError.message
          : IMAGE_UPLOAD_FAILED_MESSAGE,
      );
    } finally {
      uploading = false;
      // Reset so choosing the same file again still fires `change`.
      input.value = "";
    }
  }
</script>

<div class={["flex", "flex-col", "gap-3"]}>
  <Label class="sr-only" for={inputId}>{label}</Label>
  {#if trigger !== undefined}
    {@render trigger(openPicker)}
  {:else if value.length > 0}
    <div class={aspect === "cover" ? "h-32 w-48" : "size-32"}>
      <Avatar.Root class={["size-full", "rounded-lg"]}>
        <Avatar.Image src={value} alt="" />
        <Avatar.Fallback class={["rounded-lg"]}>
          <RiImageLine class={["size-4"]} />
        </Avatar.Fallback>
      </Avatar.Root>
    </div>
    <div class={["flex", "items-center", "gap-2"]}>
      <Button
        {id}
        type="button"
        variant="secondary"
        size="icon"
        aria-label="更换图片"
        title="更换图片"
        disabled={disabled || uploading}
        onclick={openPicker}
      >
        {#if uploading}
          <RiLoader4Line class="animate-spin" />
        {:else}
          <RiImageEditLine />
        {/if}
      </Button>
      <Button
        type="button"
        variant="secondary"
        size="icon"
        aria-label="清除图片"
        title="清除图片"
        disabled={disabled || uploading}
        onclick={() => {
          value = "";
        }}
      >
        <RiDeleteBinLine />
      </Button>
    </div>
  {:else}
    <Button
      {id}
      type="button"
      variant="outline"
      class={["w-full", "justify-start", "font-normal"]}
      disabled={disabled || uploading}
      aria-busy={uploading}
      onclick={openPicker}
    >
      {#if uploading}
        <RiLoader4Line data-icon="inline-start" class="animate-spin" />
      {:else}
        <RiImageAddLine data-icon="inline-start" />
      {/if}
      {label}
    </Button>
  {/if}
  <Input
    id={inputId}
    bind:ref={fileInput}
    type="file"
    class="sr-only"
    accept="image/jpeg,image/png,image/webp"
    disabled={disabled || uploading}
    tabindex={-1}
    onchange={(event) => {
      void onFileChange(event);
    }}
  />
</div>
