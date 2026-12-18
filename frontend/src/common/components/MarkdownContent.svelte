<script lang="ts">
  import {
    parseMarkdown,
    type MarkdownBlock,
    type MarkdownInline,
  } from "@/common/utils/markdown";

  const { content }: { content: string } = $props();
  const blocks = $derived(parseMarkdown(content));
</script>

{#snippet renderInline(nodes: MarkdownInline[])}
  {#each nodes as node, index (index)}
    {#if node.type === "text"}
      {node.text}
    {:else if node.type === "break"}
      <br />
    {:else if node.type === "strong"}
      <strong class={["font-semibold"]}
        >{@render renderInline(node.children)}</strong
      >
    {:else if node.type === "emphasis"}
      <em>{@render renderInline(node.children)}</em>
    {:else if node.type === "strikethrough"}
      <s>{@render renderInline(node.children)}</s>
    {:else if node.type === "code"}
      <code
        class={[
          "rounded-md",
          "bg-background/70",
          "px-1",
          "py-0.5",
          "font-mono",
          "text-[0.85em]",
        ]}>{node.text}</code
      >
    {:else if node.type === "link"}
      <a
        class={["font-medium", "underline", "underline-offset-2"]}
        href={node.href}
        target="_blank"
        rel="noopener noreferrer">{@render renderInline(node.children)}</a
      >
    {/if}
  {/each}
{/snippet}

{#snippet renderBlocks(nodes: MarkdownBlock[])}
  {#each nodes as block, index (index)}
    {#if block.type === "paragraph"}
      <p class={["leading-relaxed"]}>{@render renderInline(block.children)}</p>
    {:else if block.type === "heading"}
      {#if block.level <= 2}
        <h1 class={["text-base", "leading-snug", "font-semibold"]}>
          {@render renderInline(block.children)}
        </h1>
      {:else if block.level === 3}
        <h2 class={["text-sm", "leading-snug", "font-semibold"]}>
          {@render renderInline(block.children)}
        </h2>
      {:else}
        <h3 class={["text-sm", "leading-snug", "font-medium"]}>
          {@render renderInline(block.children)}
        </h3>
      {/if}
    {:else if block.type === "codeBlock"}
      <pre
        class={[
          "max-w-full",
          "overflow-x-auto",
          "rounded-xl",
          "bg-background/70",
          "p-3",
          "font-mono",
          "text-xs",
          "leading-relaxed",
        ]}><code>{block.text}</code></pre>
    {:else if block.type === "blockquote"}
      <blockquote
        class={[
          "flex",
          "flex-col",
          "gap-2",
          "border-l-2",
          "border-border",
          "pl-3",
          "text-muted-foreground",
        ]}
      >
        {@render renderBlocks(block.children)}
      </blockquote>
    {:else if block.type === "list"}
      {#if block.ordered}
        <ol class={["list-decimal", "pl-5"]} start={block.start}>
          {#each block.items as item, itemIndex (itemIndex)}
            <li class={["my-0.5", "leading-relaxed"]}>
              {@render renderInline(item)}
            </li>
          {/each}
        </ol>
      {:else}
        <ul class={["list-disc", "pl-5"]}>
          {#each block.items as item, itemIndex (itemIndex)}
            <li class={["my-0.5", "leading-relaxed"]}>
              {@render renderInline(item)}
            </li>
          {/each}
        </ul>
      {/if}
    {:else if block.type === "thematicBreak"}
      <hr class={["border-border"]} />
    {:else if block.type === "table"}
      <div class={["max-w-full", "overflow-x-auto"]}>
        <table class={["w-full", "border-collapse", "text-xs"]}>
          <thead>
            <tr>
              {#each block.header as cell, cellIndex (cellIndex)}
                <th
                  class={[
                    "border-b",
                    "border-border",
                    "px-2",
                    "py-1",
                    "text-left",
                    "font-semibold",
                  ]}
                >
                  {@render renderInline(cell)}
                </th>
              {/each}
            </tr>
          </thead>
          <tbody>
            {#each block.rows as row, rowIndex (rowIndex)}
              <tr>
                {#each row as cell, cellIndex (cellIndex)}
                  <td class={["border-b", "border-border", "px-2", "py-1"]}>
                    {@render renderInline(cell)}
                  </td>
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {/if}
  {/each}
{/snippet}

<div class={["flex", "min-w-0", "max-w-full", "flex-col", "gap-2"]}>
  {@render renderBlocks(blocks)}
</div>
