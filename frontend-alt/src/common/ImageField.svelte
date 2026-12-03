<script lang="ts">
  import { toast } from "svelte-sonner";
  import {
    RiDeleteBinLine,
    RiImageAddLine,
    RiImageEditLine,
    RiLoader4Line,
  } from "remixicon-svelte";

  import { Button } from "$lib/components/ui/button";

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
  let {
    id,
    label = "上传图片",
    value = $bindable(""),
    disabled = false,
  }: {
    id?: string;
    label?: string;
    value?: string;
    disabled?: boolean;
  } = $props();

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
  {#if value.length > 0}
    <img
      src={value}
      alt=""
      class={["h-32", "w-48", "rounded-lg", "border", "object-cover"]}
    />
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
  <input
    bind:this={fileInput}
    type="file"
    class="sr-only"
    accept="image/jpeg,image/png,image/webp"
    disabled={disabled || uploading}
    tabindex="-1"
    onchange={(event) => {
      void onFileChange(event);
    }}
  />
</div>
