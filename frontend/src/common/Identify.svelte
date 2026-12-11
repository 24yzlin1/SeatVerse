<script lang="ts">
  import { RiCameraLine, RiMailLine } from "remixicon-svelte";
  import { toast } from "svelte-sonner";

  import * as Avatar from "$lib/components/ui/avatar";
  import Button from "$lib/components/ui/button/button.svelte";
  import * as Drawer from "$lib/components/ui/drawer";
  import * as Item from "$lib/components/ui/item";

  import ImageField from "@/common/ImageField.svelte";
  import {
    ApiError,
    AVATAR_UPDATE_FAILED_MESSAGE,
    endpoints,
    request,
  } from "@/common/api";
  import type { User } from "@/common/api";
  import { authentication } from "@/common/stores/authentication.svelte";

  // Profile drawer content, shown when a session is active. `succeedCallback`
  // closes the drawer after signing out.
  const { succeedCallback }: { succeedCallback: () => void } = $props();

  const avatarUrl = $derived(authentication.user?.avatarUrl ?? "");
  const initial = $derived(
    authentication.user?.name.charAt(0).toUpperCase() ?? "",
  );

  // Persist the uploaded avatar, then refresh the shared user so the header and
  // this drawer update without a re-bootstrap. Errors are toasted here and
  // never rethrown: ImageField owns the upload feedback, this owns the save.
  async function changeAvatar(url: string): Promise<void> {
    try {
      const updated = await request<User>(endpoints.authenticationMe(), {
        method: "PATCH",
        body: { avatarUrl: url },
      });
      authentication.applyUser(updated);
      toast.success("头像已更新");
    } catch (error: unknown) {
      toast.error(
        error instanceof ApiError
          ? error.message
          : AVATAR_UPDATE_FAILED_MESSAGE,
      );
    }
  }
</script>

<Drawer.Title class={["px-4", "py-8"]}>
  <Item.Root variant="muted">
    <Item.Media class={["shrink-0"]}>
      <ImageField id="avatar" label="更换头像" onchange={changeAvatar}>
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
    <Item.Title>{authentication.user?.name}</Item.Title>
  </Item.Root>
</Drawer.Title>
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
