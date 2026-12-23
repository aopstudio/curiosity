<script lang="ts">
	import { readings } from '$lib/readings';
	import { findReadings, readingGroups } from '$lib/readingShelf';
	import { trail } from '$lib/trail.svelte';
	import type { Saved } from '$lib/wiki';

	let { saved, query='', compact=false }: {saved:Saved[];query?:string;compact?:boolean} = $props();
	let group = $state(readingGroups[0]);
	const results = $derived(query ? findReadings(query,saved) : readings.filter(item=>item.group===group));
</script>

<section aria-label="离线选读">
	<header>
		<h2>{query ? '本机搜索结果' : '离线选读'}</h2>
		{#if query || compact}<a class="text-link" href="/search?offline=1">全部选读 →</a>
		{:else}<span>{readings.length} 篇</span>{/if}
	</header>
	{#if query}
		<p>在离线选读和收藏中找到 {results.length} 篇与「{query}」相关的摘要。</p>
	{:else}
		<p>根据中文维基百科改写，打开就能读。联网后可查看原文。</p>
		<div class="groups">
			{#each readingGroups as name}
				<button aria-pressed={group===name} onclick={()=>group=name}>{name}</button>
			{/each}
		</div>
	{/if}
	<div class="readings">
		{#each compact && !query ? results.slice(0,4) : results as item (item.pageid)}
			<a href={'/article/'+item.pageid+'?offline=1'} onclick={e=>trail.link(e,item.pageid,query?'search':'direct')}>
				{item.title}<span aria-hidden="true">→</span>
			</a>
		{/each}
	</div>
</section>

<style>
	section { min-width:0; margin:18px 0 12px; }
	header,.groups,.readings a { display:flex; align-items:center; justify-content:space-between; gap:8px; }
	h2 { font-size:20px; font-weight:800; }
	header a,header span,p { font-size:14px; }
	p { color:var(--secondary); margin:8px 0 14px; }
	.groups { flex-wrap:wrap; justify-content:start; margin-bottom:12px; }
	button { font-size:14px; padding:8px 10px; border-radius:12px; border:1px solid var(--border-strong); }
	button[aria-pressed=true] { background:var(--accent-deep); color:var(--card); border-color:transparent; }
	.readings { display:grid; gap:8px; grid-template-columns:repeat(auto-fit,minmax(min(140px,100%),1fr)); }
	.readings a { border:1px solid var(--border); background:var(--card); border-radius:14px; padding:13px 14px; font-weight:700; }
	.readings a:hover { border-color:var(--accent-deep); }
	.readings span { color:var(--accent-deep); }
</style>
