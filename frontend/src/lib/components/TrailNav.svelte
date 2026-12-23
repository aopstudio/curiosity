<script lang="ts">
	import { trail, type PageRef } from '$lib/trail.svelte';
	let { steps, exploring, offline=false }: { steps: PageRef[]; exploring: boolean; offline?:boolean } = $props();
	const href = (id:number) => '/article/' + id + (offline ? '?offline=1' : '');
	const previous = $derived(steps.at(-2));
</script>

<nav aria-label="本次探索路径">
	<div>
		{#if previous}
			<a href={href(previous.pageid)} onclick={e => trail.link(e, previous!.pageid, 'back')}>← 上一站</a>
		{:else}
			<span>探索起点</span>
		{/if}
		{#if offline}
			<a href="/search?offline=1">全部选读 →</a>
		{:else if exploring}
			<a href="/explore?new=1">从别处出发</a>
		{:else}
			<a href="/explore">我的知识星图 →</a>
		{/if}
	</div>
	{#if steps.length > 1 || exploring}
		<ol>
			{#each steps as step, i}
				<li>
					{#if i < steps.length - 1}
						<a href={href(step.pageid)} onclick={e => trail.link(e, step.pageid, 'back')}>{step.title}</a>
					{:else}
						<strong aria-current="page">{step.title}</strong>
					{/if}
				</li>
			{/each}
		</ol>
	{/if}
</nav>

<style>
	nav { margin: 20px 0 10px; color: var(--secondary); font-size: 14px; }
	div, ol { display: flex; align-items: center; gap: 4px 12px; flex-wrap: wrap; }
	div { justify-content: space-between; font-weight: 700; }
	ol { list-style: none; margin: 6px 0; }
	li { max-width: 100%; }
	li:not(:last-child)::after { content: '›'; margin-left: 12px; color: var(--muted); }
	a { color: var(--accent-deep); display: inline-block; padding: 5px 0; }
	a:hover { text-decoration: underline; }
	strong { color: var(--ink); }
</style>
