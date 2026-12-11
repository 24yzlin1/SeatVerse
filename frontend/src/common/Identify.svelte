<script lang="ts">
  import { RiCameraLine, RiMailLine, RiPencilLine } from "remixicon-svelte";
  import { toast } from "svelte-sonner";

  import * as Avatar from "$lib/components/ui/avatar";
  import { Button } from "$lib/components/ui/button";
  import * as Drawer from "$lib/components/ui/drawer";
  import * as Item from "$lib/components/ui/item";

  import ImageField from "@/common/ImageField.svelte";
  import {
    ApiError,
    AVATAR_UPDATE_FAILED_MESSAGE,
    endpoints,
    request,
    USERNAME_UPDATE_FAILED_MESSAGE,
  } from "@/common/api";
  import type { User } from "@/common/api";
  import { authentication } from "@/common/stores/authentication.svelte";

  // Profile drawer content, shown when a session is active. `succeedCallback`
  // closes the drawer after signing out.
  const { succeedCallback }: { succeedCallback: () => void } = $props();

  let savingName = $state(false);
  const avatarUrl = $derived(authentication.user?.avatarUrl ?? "");
  const initial = $derived(
    authentication.user?.name.charAt(0).toUpperCase() ?? "",
  );

  async function saveProfileField(
    field: "name" | "avatarUrl",
    value: string,
  ): Promise<void> {
    const token = authentication.token;
    try {
      const updated = await request<User>(endpoints.authenticationMe(), {
        method: "PATCH",
        body: { [field]: value },
      });
      const currentUser = authentication.user;
      if (authentication.token !== token || currentUser?.id !== updated.id) {
        return;
      }
      // Name and avatar saves can finish in either order.
      authentication.applyUser({ ...currentUser, [field]: updated[field] });
      toast.success(field === "name" ? "用户名已更新" : "头像已更新");
    } catch (error: unknown) {
      const fallback =
        field === "name"
          ? USERNAME_UPDATE_FAILED_MESSAGE
          : AVATAR_UPDATE_FAILED_MESSAGE;
      toast.error(error instanceof ApiError ? error.message : fallback);
    }
  }

  async function changeName(): Promise<void> {
    const user = authentication.user;
    if (!user || savingName) {
      return;
    }

    const name = window.prompt("请输入新的用户名", user.name)?.trim();
    if (name === undefined || name === user.name) {
      return;
    }

    savingName = true;
    try {
      await saveProfileField("name", name);
    } finally {
      savingName = false;
    }
  }
</script>

<div class={["px-4", "py-8"]}>
  <Drawer.Title class="sr-only">个人中心</Drawer.Title>
  <Item.Root variant="muted" class="flex-nowrap">
    <Item.Media class={["shrink-0"]}>
      <ImageField
        id="avatar"
        label="更换头像"
        onchange={(url) => saveProfileField("avatarUrl", url)}
      >
        {#snippet trigger(open)}
          <button
            type="button"
            class={[
              "relative",
              "rounded-full",
              "outline-none",
              "focus-visible:ring-3",
              "focus-visible:ring-ring/30",
            ]}
            aria-label="更换头像"
            title="更换头像"
            onclick={() => open()}
          >
            <Avatar.Root size="lg">
              {#if avatarUrl}
                <Avatar.Image src={avatarUrl} alt="" />
              {/if}
              <Avatar.Fallback>{initial}</Avatar.Fallback>
            </Avatar.Root>
            <span
              class={[
                "absolute",
                "-right-0.5",
                "-bottom-0.5",
                "rounded-full",
                "bg-background",
                "p-1",
                "text-muted-foreground",
              ]}
            >
              <RiCameraLine class={["size-3.5"]} />
            </span>
          </button>
        {/snippet}
      </ImageField>
    </Item.Media>
    <div class="flex min-w-0 items-center gap-2">
      <Item.Title class="min-w-0">
        <span class="truncate">{authentication.user?.name}</span>
      </Item.Title>
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="编辑用户名"
        title="编辑用户名"
        disabled={savingName}
        onclick={changeName}
      >
        <RiPencilLine aria-hidden="true" />
      </Button>
    </div>
  </Item.Root>
</div>
<div class={["h-full", "px-4", "flex", "flex-col", "gap-2"]}>
  <Item.Item class={["click-link", "p-0"]}>
    <Item.Media class={["size-8"]}>
      <RiMailLine class={["size-4"]} />
    </Item.Media>
    <Item.Content>
      <Item.Title>{authentication.user?.email ?? "未知"}</Item.Title>
    </Item.Content>
  </Item.Item>
</div>
<Drawer.Footer class={["px-4", "py-8"]}>
  <Button
    onclick={() => {
      authentication.logout();
      succeedCallback();
    }}
    >登出
  </Button>
</Drawer.Footer>
