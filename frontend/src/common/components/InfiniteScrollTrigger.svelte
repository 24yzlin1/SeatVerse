<script lang="ts">
  const {
    hasMore,
    loading,
    onLoadMore,
    rootMargin = "0px 0px 320px 0px",
  }: {
    hasMore: boolean;
    loading: boolean;
    onLoadMore: () => void;
    rootMargin?: string;
  } = $props();

  let sentinel = $state<HTMLDivElement | null>(null);
  let isIntersecting = $state(false);
  let requestedWhileVisible = $state(false);

  $effect(() => {
    if (!hasMore) {
      isIntersecting = false;
      return;
    }
    const node = sentinel;
    if (node === null) {
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        isIntersecting = entry?.isIntersecting ?? false;
      },
      { rootMargin },
    );
    observer.observe(node);
    return () => {
      observer.disconnect();
    };
  });

  $effect(() => {
    if (!isIntersecting || loading) {
      requestedWhileVisible = false;
      return;
    }
    if (!hasMore) {
      requestedWhileVisible = false;
      return;
    }
    if (requestedWhileVisible) {
      return;
    }
    requestedWhileVisible = true;
    onLoadMore();
  });
</script>

{#if hasMore}
  <div
    bind:this={sentinel}
    class={["h-px", "w-full", "shrink-0"]}
    aria-hidden="true"
  ></div>
{/if}
