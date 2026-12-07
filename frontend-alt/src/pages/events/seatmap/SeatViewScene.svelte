<script lang="ts">
  import { Canvas } from "@threlte/core";
  import { AgXToneMapping, PCFShadowMap } from "three";

  import Error from "@/common/Error.svelte";

  import SeatViewWorld from "./SeatViewWorld.svelte";
  import type { StaticSeat } from "@/common/api";

  // Canvas wrapper for the read-only seat perspective preview; a WebGL
  // failure only degrades the drawer content, the booking flow stays usable.
  const props: {
    seats: readonly StaticSeat[];
    focusSeat: StaticSeat;
  } = $props();
</script>

<Canvas
  renderMode="on-demand"
  shadows={PCFShadowMap}
  dpr={[1, 1.75]}
  toneMapping={AgXToneMapping}
>
  <SeatViewWorld seats={props.seats} focusSeat={props.focusSeat} />
</Canvas>
