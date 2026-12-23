<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { session } from '$lib/session.svelte';
	import { journal } from '$lib/journal.svelte';
	import { trail } from '$lib/trail.svelte';
	import { resolveTopics, type Entry, type Saved, type Hit } from '$lib/wiki';
	import type { Sky, Line, Star } from '$lib/atlas';
	import SkyCanvas from './SkyCanvas.svelte';

	let { entry, links, saved, compact=false }: {
		entry:Entry; links:string[]; saved:Saved[]; compact?:boolean;
	} = $props();
	let hits = $state.raw<Hit[]>([]);
	const data = $derived(journal.view(saved,session.taxonomy?.category_labels));
	const pageid = $derived(entry.pageid);
	const moment = $derived.by(()=>{
		if (!session.prefs?.history_enabled || !journal.loaded) return '';
		const node = data.byId.get(pageid);
		if (!node) return '';
		const bridge = data.bridges.find(b=>b.at===node.last && b.id===pageid);
		if (bridge) return '这次阅读让星图中的 '+bridge.groups+' 片区域连在了一起。';
		if (node.first===node.last && node.domain!=='unknown' &&
			!data.nodes.some(n=>n.domain===node.domain && n.first<node.first))
			return '第一次点亮「'+session.domainName(node.domain)+'」领域。';
		const previous = data.byId.get(data.steps[node.last]?.from_pageid ?? 0);
		if (previous && node.domain!=='unknown' && previous.domain!=='unknown' && previous.domain!==node.domain)
			return '你刚刚从'+session.domainName(previous.domain)+'走到了'+session.domainName(node.domain)+'。';
		if (node.count>1 && data.steps[node.last].source!=='back')
			return '又见面了。这是你第 '+node.count+' 次打开「'+node.title+'」。';
		return '';
	});
	const sky = $derived.by(()=>{
		const root = data.byId.get(pageid);
		const nodes:Star[] = root ? [root] : [];
		const lines:Line[] = [];
		const ids = new Set([pageid]);
		function add(line:Line, title='') {
			const id = line.from===pageid ? line.to : line.from;
			if (ids.has(id) || ids.size>=7) return;
			const item = saved.find(s=>s.pageid===id);
			const n = data.byId.get(id);
			if (!n && !title) return;
			nodes.push(n ?? {id,title,count:0,domain:'unknown',first:0,last:0,component:id,
				saved:!!item,favorite:!!item?.favorite,unseen:true});
			ids.add(id);
			lines.push(line);
		}
		for (const l of data.lines.filter(l=>l.from===pageid || l.to===pageid)
			.sort((a,b)=>Number(b.kind==='walk')-Number(a.kind==='walk') || b.at-a.at).slice(0,3)) add(l);
		for (const hit of hits) add({from:pageid,to:hit.pageid,reason:'维基百科页面链接',kind:'knowledge',count:1,at:0},hit.title);
		return {nodes,lines} satisfies Sky;
	});

	function follow(id:number) {
		if (id===pageid) { document.getElementById('entry-summary')?.focus(); return; }
		trail.plan(id,'related',pageid);
		void goto('/article/'+id+'?graph=1');
	}

	onMount(()=>{
		const controller = new AbortController();
		if (links.length) {
			// Prefer links mentioned in the lead over incidental navigation links.
			const ordered = [...new Set([...links.filter(t=>entry.summary.includes(t)),...links])].slice(0,10);
			void resolveTopics(ordered,pageid,controller.signal).then(rows=>{
				if (!controller.signal.aborted) hits=rows.filter(r=>!r.ambiguous).slice(0,compact?3:6);
			}).catch(()=>{ /* The original links are still available in the article. */ });
		}
		return ()=>controller.abort();
	});
</script>

{#if compact && hits.length}
	<div class="topics" aria-label="从这篇出发">
		<span>从这篇出发</span>
		{#each hits as hit}
			<a href={'/article/'+hit.pageid} onclick={e=>trail.link(e,hit.pageid,'related',pageid)}>{hit.title} →</a>
		{/each}
	</div>
{:else if !compact && sky.nodes.length}
	<section aria-label="局部星图">
		<header><h2>围绕「{entry.title}」探索</h2><a href={'/explore?star='+pageid}>全局星图 ↗</a></header>
		{#if moment}<p class="moment" role="status">{moment}</p>{/if}
		<SkyCanvas {sky} local center={pageid} selected={pageid} onpick={follow}/>
		<p>实心是打开过的词条，空心是新的方向。点击节点直接阅读。</p>
		<div class="topics">
			{#each sky.nodes.slice(1) as n}
				<a href={'/article/'+n.id+'?graph=1'} onclick={e=>trail.link(e,n.id,'related',pageid)}>{n.unseen?'○':'●'} {n.title} →</a>
			{/each}
		</div>
	</section>
{/if}

<style>
	section { margin:18px 0 28px; }
	header,.topics { display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px; font-size:14px; }
	header { justify-content:space-between; margin:12px 0; }
	h2 { font-weight:800; font-size:20px; }
	a { color:var(--accent-deep); font-weight:700; }
	a:hover { text-decoration:underline; }
	span,p { font-size:13px; color:var(--secondary); }
	p { margin:10px 0; }
	.moment { padding:10px 14px; border-radius:10px; background:var(--accent-soft); color:var(--accent-deep); font-size:14px; }
	.topics a { padding:4px 0; }
</style>
