<script lang="ts">
	import { onMount, tick } from 'svelte';
	import { page } from '$app/state';
	import { api } from '$lib/api';
	import { session } from '$lib/session.svelte';
	import { toast } from '$lib/toast.svelte';
	import { trail } from '$lib/trail.svelte';
	import { buildAtlas, routeTo, type Journey, type Step } from '$lib/atlas';
	import { journal } from '$lib/journal.svelte';
	import { sourceLabels } from '$lib/reading';
	import type { Saved } from '$lib/wiki';
	import BridgePicks from './BridgePicks.svelte';
	import AtlasBoard from './AtlasBoard.svelte';
	import Icon from './Icon.svelte';

	const paths = page.url.searchParams.get('view')==='paths';
	const keep = $derived(!!session.prefs?.history_enabled);
	const labels = $derived(session.taxonomy?.category_labels ?? {});
	let saved = $state.raw<Saved[]>([]);
	let online = $state(false);
	let loading = $state(true);
	let error = $state('');
	let busy = $state(false);
	let selected = $state('');
	let query = $state('');
	let limit = $state(10);
	let logLimit = $state(60);
	let input = $state('');
	let controller = new AbortController();
	const atlas = $derived(journal.view(saved,labels));
	const domains = $derived(new Set(atlas.nodes.map(n=>n.domain).filter(d=>d!=='unknown')));
	const active = $derived(atlas.paths.find(p=>p.id===selected));
	const branch = $derived(active && buildAtlas(active.steps,new Map(atlas.nodes.map(n=>[n.id,n.title])),saved,
		atlas.lines.filter(l=>l.kind==='knowledge'),new Map(atlas.nodes.map(n=>[n.id,n.domain]))));
	const name = (id:number)=>atlas.byId.get(id)?.title ?? '词条 #'+id;
	const stamp = (s:Step)=>new Date(s.timestamp).toLocaleString('zh-CN',{year:'numeric',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
	const term = $derived(query.trim().toLocaleLowerCase());
	const shown = $derived(atlas.paths.filter(p=>!term || [...p.pages].some(id=>
		String(id)===term || name(id).toLocaleLowerCase().includes(term))));
	const focused = $derived(Number(page.url.searchParams.get('star')) || undefined);

	async function load() {
		controller.abort();
		controller = new AbortController();
		const {signal}=controller;
		error='';
		try {
			const [items] = await Promise.all([
				api.get<{enabled:boolean;items:Saved[]}>('/api/directory',signal),
				journal.refresh(session.prefs!,signal)
			]);
			if (signal.aborted) return;
			saved=items.items;
			online=items.enabled;
			loading=false;
			if (online && keep) await journal.enrich(labels,signal);
		} catch {
			if (!signal.aborted) error='未能读取个人目录，请检查连接后重试。';
		} finally {
			if (!signal.aborted) loading=false;
		}
	}

	async function openPath(id:string) {
		selected=id;
		logLimit=60;
		await tick();
		document.getElementById('path-heading')?.focus();
	}

	async function remove(p:Journey) {
		if (busy || !keep || !session.prefs ||
			!confirm('删除从「'+name(p.steps[0].pageid)+'」出发的整条路径？本次的 '+p.steps.length+' 次打开、分支和原文点击都会删除，其他路径和收藏保留。')) return;
		busy=true;
		try {
			const result=await api.post<{history_version:number}>('/api/activity/remove',{
				root_id:p.id,version:session.prefs.history_version
			},controller.signal);
			if (controller.signal.aborted) return;
			session.prefs.history_version=result.history_version;
			session.resetReading();
			selected='';
			loading=true;
			await load();
			toast.show('已删除这条路径及其分支');
		} catch (e) {
			if (!controller.signal.aborted) toast.show(e instanceof Error?e.message:'删除失败，请重试');
		} finally { busy=false; }
	}
	onMount(()=>{ trail.restoring=false; void load(); return ()=>controller.abort(); });
</script>

<svelte:head><title>{paths?'探索路径':'知识星图'} · Curiosity</title></svelte:head>
{#snippet resume(step:Step)}
	<a class="text-link" href={'/article/'+step.pageid} onclick={e=>trail.resume(e,routeTo(atlas,step))}>继续探索 →</a>
{/snippet}
{#snippet row(p:Journey)}
	<div class="path-row">
		<small>{stamp(p.steps[0])} · {sourceLabels[p.steps[0].source]}</small>
		<h2><button onclick={()=>openPath(p.id)}>{name(p.steps[0].pageid)}{#if p.pages.size>1} <span>出发</span>{/if}</button></h2>
		<p class="sequence">
			{#each p.steps.slice(0,6) as step,i}
				{#if i}
					{#if step.source==='back'}<span>↩ 返回</span>
					{:else if step.source==='resume'}<span>↻ 继续</span>
					{:else if step.from_pageid && step.from_pageid!==p.steps[i-1].pageid}
						<span>↳ 从「{name(step.from_pageid)}」转到</span>
					{:else}<span>→</span>{/if}
				{/if}
				<a href={'/article/'+step.pageid} onclick={e=>trail.resume(e,routeTo(atlas,step))}>{name(step.pageid)}</a>
			{/each}
			{#if p.steps.length>6}…{/if}
		</p>
		<div class="row-actions">
			<small>{p.pages.size} 个词条 · {p.steps.length} 次打开</small>
			<button class="text-link" onclick={()=>openPath(p.id)}>查看路径</button>
			{@render resume(p.steps[p.steps.length-1])}
			<button class="remove" disabled={busy} onclick={()=>remove(p)}>删除路径</button>
		</div>
	</div>
{/snippet}

<main>
	<header class="heading">
		<div>
			<p class="eyebrow"><Icon name="explore" size={17}/> 探索</p>
			<h1>{keep?'我的知识星图':'本次探索'}</h1>
		</div>
		<a href="/explore?new=1" class="btn btn--ghost btn--sm"><Icon name="plus" size={16}/>探索新主题</a>
	</header>
	{#if !keep}
		<p class="privacy">只显示当前路径，刷新后不保留。<a class="text-link" href="/settings#data">开启探索历史</a>，让不同时间读过的词条相遇。</p>
	{:else}
		<nav aria-label="探索视图">
			<a href="/explore" aria-current={!paths?'page':undefined} onclick={()=>selected=''}>知识星图</a>
			<a href="/explore?view=paths" aria-current={paths?'page':undefined} onclick={()=>selected=''}>探索路径</a>
			<a class="prefs" href="/settings#data">历史设置</a>
		</nav>
	{/if}
	{#if error || journal.failed}
		<p class="status-banner" role="alert">{error || '无法同步探索历史。请检查网络及历史设置。'} <button class="text-link" onclick={load}>重试</button></p>
	{/if}
	{#if loading && !atlas.nodes.length}
		<p class="loading-block" role="status">正在整理探索足迹…</p>
	{:else if atlas.nodes.length}
		{#if journal.partial || !online}
			<p class="small muted">部分名称和百科关联暂时不可用，已保留打开记录和路径。 <button class="text-link" onclick={load}>重试</button></p>
		{/if}
		{#if keep && online && (journal.checking || journal.hasMore)}
			<div class="pending" role="status">
				{#if journal.checking}正在核对词条名称和百科关联…
				{:else}
					<span>已载入全部访问记录，还有百科信息待核对。</span>
					<button class="text-link" onclick={()=>journal.enrich(labels,controller.signal)}>继续核对 →</button>
				{/if}
			</div>
		{/if}
		{#if active && branch}
			<div class="path-head">
				<button class="text-link" onclick={()=>selected=''}>← {paths?'全部路径':'全局星图'}</button>
				<h2 id="path-heading" tabindex="-1">从「{name(active.steps[0].pageid)}」出发</h2>
				<small>{active.pages.size} 个词条 · {active.steps.length} 次打开</small>
			</div>
			{#key active.id}<AtlasBoard atlas={branch} inPath />{/key}
			<h2 class="log">沿途记录</h2>
			<ol>
				{#each active.steps.slice(0,logLimit) as step,i}
					<li>
						<b>{i+1}</b>
						<div>
							<small>{stamp(step)} · {sourceLabels[step.source]}</small>
							<p>{#if step.from_pageid}{name(step.from_pageid)} → {/if}
								<a class="text-link" href={'/article/'+step.pageid} onclick={e=>trail.resume(e,routeTo(atlas,step))}>{name(step.pageid)}</a>
							</p>
						</div>
					</li>
				{/each}
			</ol>
			{#if active.steps.length>logLimit}
				<p><button class="text-link" onclick={()=>logLimit+=60}>显示更多沿途记录 ↓</button></p>
			{/if}
			<button class="remove" disabled={busy} onclick={()=>active && remove(active)}>删除这条路径</button>
		{:else if paths && keep}
			<div class="summary"><strong>{atlas.paths.length}</strong> 条路径 · 按最近活动排序，返回后走过的分支也会保留。</div>
			<input type="search" class="input" placeholder="输入沿途的任一词条" aria-label="搜索探索路径" bind:value={query} oninput={()=>limit=10}/>
			{#each shown.slice(0,limit) as p (p.id)}
				{@render row(p)}
			{:else}<p class="small muted">没有匹配的探索路径。</p>{/each}
			{#if limit<shown.length}<button class="text-link" onclick={()=>limit+=10}>更早的路径 ↓</button>{/if}
		{:else}
			<div class="summary metrics">
				<span><strong>{atlas.nodes.length}</strong> 个词条</span>
				{#if keep}<span><strong>{atlas.paths.length}</strong> 条路径</span>{/if}
				{#if domains.size}<span><strong>{domains.size}</strong> 个领域</span>{/if}
				<span><strong>{atlas.components}</strong> 片独立区域</span>
			</div>
			<AtlasBoard {atlas} initial={focused} onpath={keep?openPath:undefined} />
			<p class="note">点击节点查看足迹，拖动画布或双指缩放。节点越大，打开次数越多。◆ 表示已收藏，★ 表示特别喜欢。<br/>
				关联来自维基百科页面链接和 Wikidata 声明，可能不完整。单独的词条也会保留。</p>
			{#if keep && online && atlas.components>1}<BridgePicks/>{/if}
		{/if}
	{:else if !journal.failed && !error}
		<section class="start">
			<Icon name="explore" size={42} />
			<h2>从一颗星开始</h2>
			<p>打开一篇词条，沿着里面的链接读下去。每个独立的起点都可以慢慢长出分支。</p>
			<form action="/search" class="search-box">
				<input type="search" name="q" bind:value={input} required maxlength="100" placeholder="从感兴趣的词条出发" aria-label="搜索维基百科"/>
				<button class="btn btn--primary btn--sm" disabled={!input.trim()}>搜索</button>
			</form>
			<a href="/" class="text-link">随机读一篇 →</a>
		</section>
	{/if}
</main>

<style>
	main { max-width:1280px; margin:auto; padding:clamp(18px,3.5vw,46px) clamp(16px,3.2vw,46px) calc(110px + env(safe-area-inset-bottom)); overflow-wrap:anywhere; }
	.heading,.eyebrow,nav,.summary,.row-actions,.sequence,li { display:flex; align-items:center; gap:8px 18px; }
	.heading { justify-content:space-between; margin-bottom:20px; flex-wrap:wrap; }
	.eyebrow { color:var(--accent-deep); font-size:13px; font-weight:750; gap:6px; margin-bottom:8px; }
	h1 { font-size:clamp(26px,3vw,38px); font-weight:850; }
	h2 { font-size:clamp(21px,2.3vw,27px); font-weight:800; margin:8px 0; }
	h2 span { font-size:16px; color:var(--secondary); }
	nav { border-bottom:1px solid var(--border-strong); gap:22px; font-size:15px; font-weight:700; }
	nav a { padding:8px 0 10px; }
	nav a[aria-current] { color:var(--accent-deep); box-shadow:inset 0 -3px var(--accent); }
	.prefs { margin-left:auto; font-size:13px; font-weight:500; color:var(--secondary); }
	.summary { margin:16px 0; flex-wrap:wrap; font-size:14px; color:var(--secondary); }
	strong { font:600 26px var(--display); color:var(--ink); vertical-align:middle; }
	.pending { display:flex; flex-wrap:wrap; gap:4px 14px; margin-top:10px; }
	.privacy,.note,.pending,small { color:var(--secondary); font-size:13px; }
	.privacy { border-bottom:1px solid var(--border); padding-bottom:14px; }
	.note { margin-top:18px; }
	.start { text-align:center; margin-top:32px; padding:clamp(30px,6vw,78px) 20px; border-radius:20px; background:radial-gradient(ellipse at 45% 35%,#164350,#0c2131); color:#e6fff9; }
	.start :global(svg) { margin:auto; color:#9ff7d8; }
	.start p { max-width:420px; margin:12px auto; font-size:15px; color:#c2dde3; }
	.start h2 { margin-top:20px; }
	.start a { color:#adf5d9; }
	.start form { max-width:480px; margin:22px auto; color:var(--ink); background:var(--card); padding:8px 10px 10px 16px; border:0; }
	.start input { min-width:0; font:500 16px var(--sans); }
	.path-head,.path-row { padding:20px 0; border-bottom:1px solid var(--border-strong); }
	.sequence,.row-actions { font-size:14px; flex-wrap:wrap; }
	.sequence { gap:4px 10px; margin:12px 0; }
	.sequence span { color:var(--muted); }
	.row-actions small { margin-right:auto; }
	.remove { color:var(--danger); font-size:14px; padding:10px 0; }
	.log { margin-top:26px; }
	li { border-bottom:1px solid var(--border); padding:10px 0; }
	li b { font:italic 22px var(--display); color:var(--accent); min-width:28px; }
	@media(max-width:620px) {
		.heading { margin-bottom:10px; }
		.eyebrow { display:none; }
		nav { gap:16px; }
		.metrics { display:grid; grid-auto-flow:column; gap:4px; justify-content:space-between; margin:14px 0; font-size:12px; }
		.metrics strong { display:block; line-height:1; font-size:22px; }
	}
	button:hover,a:not(.btn):hover { text-decoration:underline; }
</style>
