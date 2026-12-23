<script lang="ts">
	import { journal } from '$lib/journal.svelte';
	import { trail } from '$lib/trail.svelte';
	import { onMount } from 'svelte';
	import { directEdges, graph, peers, type Peer, type Edge, type Entry } from '$lib/wiki';
	let { entry, categories, links }: { entry:Entry; categories: string[]; links: string[] } = $props();
	const {pageid,title,qid} = $derived(entry);
	let similar = $state<Peer[]>([]);
	let pending = $state(false);
	let failed = $state(false);
	let start = $state(0);
	const controller = new AbortController();
	async function findPeers() {
		pending = true;
		failed = false;
		try {
			const signal = controller.signal;
			const direct = qid ? graph(qid, signal) : Promise.resolve([]);
			void direct.then(result => { if (!signal.aborted) { edges = directEdges(result); journal.direct(pageid,edges); } }, () => { edges = []; });
			similar = await peers(qid ?? '', direct, signal, { pageid, categories, links, entry });
			start = 0;
		} catch {
			failed = true;
		} finally {
			pending = false;
		}
	}
	let edges = $state<Edge[]>([]);
	onMount(() => {
		void findPeers();
		return () => controller.abort();
	});
</script>

<section aria-label="Wikidata 关系图">
	{#if pending || failed || similar.length || edges.length}
		<div class="peers">
			<header><strong>同类探索</strong>
				{#if similar.length > 6}
					<button class="text-link" onclick={() => start = start + 6 >= similar.length ? 0 : start + 6}>换一组 ↻</button>
				{/if}
			</header>
			{#if pending}
				<p role="status">正在查找与「{title}」同类的词条…</p>
			{:else if failed}
				<p>同类查询暂时不可用。<button class="text-link" onclick={findPeers}>重试</button></p>
			{:else if similar.length}
				<p>依据维基百科分类或 Wikidata 声明推荐，点击直接阅读摘要。</p>
				<div class="grid-peers">
					{#each similar.slice(start, start + 6) as peer}
						<a href={'/article/' + peer.pageid} onclick={e => trail.link(e, peer.pageid, 'related', pageid)}>{peer.title} ↗<small>{peer.reason}</small></a>
					{/each}
				</div>
			{:else}
				<p>暂未找到有中文词条的同类概念。</p>
			{/if}
		</div>
	{/if}
	{#if edges.length}
		<strong>直接关系</strong>
		<div class="tree">
			<a class="root" href={'https://www.wikidata.org/wiki/' + qid} target="_blank" rel="noreferrer">{title}</a>
			<div>
				{#each edges as edge}
					<a class="node" href={'/article/' + edge.pageid}
						onclick={e => { if (edge.pageid) trail.link(e, edge.pageid, 'related', pageid); }}>
						<small>{edge.relation}</small>{edge.title} →
					</a>
				{/each}
			</div>
		</div>
		<p class="small muted">Wikidata · CC0 · 仅展示部分有中文词条的关系。</p>
	{/if}
</section>

<style>
	.tree { display:grid; grid-template-columns: 36% 1fr; gap: 32px; align-items:center; padding:16px 0; }
	a { display:block; position:relative; border-radius:16px; padding:12px; font-weight:750; overflow-wrap:anywhere; }
	.root { background:var(--accent-soft); color:var(--accent-deep); text-align:center; }
	.node { background:var(--card); border:2px solid var(--border); margin:10px 0; }
	small { display:block; color:var(--accent); }
	.tree > div { position:relative; }
	.tree > div::before { content:''; position:absolute; left:-16px; top:49px; bottom:49px; border-left:2px solid var(--border-strong); }
	.tree a::after { content:''; position:absolute; width:18px; top:50%; left:-18px; border-top:2px solid var(--border-strong); }
	.tree .root::after { left:100%; }
	.node:hover { border-color:var(--accent); }
	.peers { margin:16px 0 24px; }
	header { display:flex; align-items:center; justify-content:space-between; }
	.peers p { font-size:14px; color:var(--secondary); margin:6px 0 12px; }
	.grid-peers { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,205px),1fr)); gap:10px; }
	.grid-peers a { background:var(--accent-soft); border:2px solid transparent; line-height:1.5; }
	.grid-peers a:hover { border-color:var(--accent); }
	.grid-peers small { font-weight:500; margin-top:5px; color:var(--accent-deep); }
</style>
