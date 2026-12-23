<script lang="ts">
	import { session } from '$lib/session.svelte';
	import { journal } from '$lib/journal.svelte';
	import { routeTo } from '$lib/atlas';
	import type { Saved } from '$lib/wiki';
	import SkyCanvas from './SkyCanvas.svelte';
	import Resume from './Resume.svelte';
	let { saved }: { saved:Saved[] } = $props();
	const data = $derived(journal.view(saved,session.taxonomy?.category_labels));
	const keep = $derived(session.prefs?.history_enabled);
	const last = $derived(data.steps.at(-1));
	const prior = $derived(data.steps.findLast(s=>s.source!=='random' && s.event_id!==last?.event_id) ?? data.steps.at(-2));
	const previous = $derived(prior ? routeTo(data,prior) : []);
	const newCount = $derived(data.nodes.filter(n=>Date.parse(data.steps[n.first].timestamp)>=Date.now()-7*86400000).length);
	const areas = $derived(new Set(data.nodes.map(n=>n.domain).filter(d=>d!=='unknown')));
	const bridge = $derived(data.bridges.at(-1));
</script>

<aside aria-label="我的星图概览">
	<header><h2>{keep?'我的知识星图':'本次探索'}</h2><a href="/explore">查看星图 →</a></header>
	{#if data.nodes.length}
		<a href="/explore" class="mini" aria-label="打开完整知识星图">
			<SkyCanvas sky={data} compact selected={last?.pageid}/>
		</a>
	{/if}
	{#if keep}
		{#if journal.failed}
			<p>历史暂未同步，<a href="/explore">前往星图重试</a>。</p>
		{:else}
			<div class="counts">
				<span><b>{data.nodes.length}</b>词条</span>
				<span><b>{data.paths.length}</b>路径</span>
				{#if areas.size}<span><b>{areas.size}</b>领域</span>{/if}
			</div>
			{#if bridge}
				<p>「{data.byId.get(bridge.id)?.title}」连接了 {bridge.groups} 片区域。</p>
			{:else if newCount}<p>近 7 天，新点亮了 {newCount} 个词条。</p>{/if}
			{#if previous.length}<Resume path={previous} />{/if}
		{/if}
	{:else}
		<p>沿着词条间的链接，点亮你的第一条路径。当前只在本次浏览中显示。</p>
		<a href="/settings#data">开启探索历史 →</a>
	{/if}
	<a class="shelf" href="/journey">我的目录 <span>{saved.length} 篇收藏 →</span></a>
</aside>

<style>
	aside { min-width:0; font-size:14px; }
	header,.counts,.shelf { display:flex; align-items:center; justify-content:space-between; gap:8px; }
	header { margin:16px 0; flex-wrap:wrap; }
	h2 { font-size:20px; font-weight:800; }
	a { color:var(--accent-deep); font-weight:700; }
	a:hover { text-decoration:underline; }
	.mini { display:block; height:195px; }
	.counts { margin:16px 0 0; gap:18px; justify-content:flex-start; flex-wrap:wrap; }
	.counts span,p { color:var(--secondary); }
	b { font:600 25px var(--display); margin-right:5px; color:var(--ink); }
	p { margin:12px 0; }
	.shelf { margin-top:16px; padding:12px 0; border-top:1px solid var(--border-strong); }
	.shelf span { font-weight:500; color:var(--secondary); }
</style>
