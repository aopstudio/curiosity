<script lang="ts">
	import { trail } from '$lib/trail.svelte';
	import type { PageRef } from '$lib/trail.svelte';
	let { path }: { path: PageRef[] } = $props();
	const last = $derived(path.at(-1));
</script>

{#if last}
	<a class="resume" href={'/article/' + last.pageid} onclick={e => trail.resume(e, path)}>
		<span>继续上次探索</span>
		<strong>{path.slice(-3).map(s=>s.title).join(' → ')}</strong>
		<span aria-hidden="true">→</span>
	</a>
{/if}

<style>
	.resume { display: flex; align-items: center; flex-wrap:wrap; gap: 4px 12px; border-block: 1px solid var(--border-strong);
		padding: 12px 0; font-size: 14px; color: var(--accent-deep); }
	.resume span:first-child { width:100%; color:var(--secondary); }
	strong { flex: 1; font-size: 16px; }
	.resume:hover strong { text-decoration: underline; }
</style>
