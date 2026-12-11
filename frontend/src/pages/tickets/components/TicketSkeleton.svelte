<script lang="ts">
  import * as Item from "$lib/components/ui/item";
  import { Skeleton } from "$lib/components/ui/skeleton";
</script>

<!-- Mirrors TicketView: header card, four meta rows, QR card, action bar. -->
<div class={["pt-4", "px-6"]}>
  <Item.Root variant="muted" class={["flex-nowrap", "overflow-hidden"]}>
    <Item.Media variant="image">
      <Skeleton class={["size-10", "rounded-full"]} />
    </Item.Media>
    <Item.Content class={["gap-2"]}>
      <Skeleton class={["h-5", "w-40", "rounded-md"]} />
      <Skeleton class={["h-5", "w-16", "rounded-full"]} />
    </Item.Content>
  </Item.Root>
  <div class={["py-4", "flex", "flex-col", "gap-2"]}>
    {#each Array(4) as _, index (index)}
      <Item.Root class={["p-0"]}>
        <Item.Media class={["size-8"]} variant="icon">
          <Skeleton class={["size-8", "rounded-lg"]} />
        </Item.Media>
        <Item.Content>
          <Skeleton class={["h-4", "w-48", "rounded-md"]} />
        </Item.Content>
      </Item.Root>
    {/each}
  </div>
</div>
<div class={["px-6", "py-4"]}>
  <Skeleton class={["h-72", "w-full", "rounded-2xl"]} />
</div>
<section
  class={["h-14", "px-6", "flex", "items-center", "justify-end", "gap-2"]}
>
  <Skeleton class={["size-9", "rounded-lg"]} />
  <Skeleton class={["size-9", "rounded-lg"]} />
</section>
