<script lang="ts">
	import WikiNotice from '$lib/components/WikiNotice.svelte';
	import BridgePicks from '$lib/components/BridgePicks.svelte';
	import JourneyReport from '$lib/components/JourneyReport.svelte';
	import { onMount } from 'svelte';
	import { api, ApiError, deviceOnly } from '$lib/api';
	import { session } from '$lib/session.svelte';
	import { trail } from '$lib/trail.svelte';
	import { loadIssue, saveIssue, watchIssueDay } from '$lib/issue';
	import { candidatePool } from '$lib/dailySources';
	import { blocked, reduction, replaceOne,
		type Candidate, type DailyContext } from '$lib/daily';
	import { categoryEvidence, preview } from '$lib/wiki';

	type Action = 'like' | 'hide' | 'reduce' | 'swap';
	type Undo = { before: Candidate[]; id: number; action: Action; target?: string; prior?: string | null };
	const endpoint = '/api/recommendations/directory';
	const labels = { interest: '兴趣延伸', cross: '跨领域', random: '随机发现' };
	const reasons = { link: '页面链接', peer: '同类词条', mention: '延伸阅读' };
	let ctx = $state<DailyContext>();
	let picks = $state<Candidate[]>([]);
	let pool: Candidate[] = [];
	let loading = $state(true);
	let busy = $state(false);
	let error = $state('');
	let note = $state('');
	let undo = $state<Undo>();
	let controller = new AbortController();
	let skipped = new Set<number>();
	const categories = $derived(session.taxonomy?.category_labels ?? {});

	function why(pick: Candidate) {
		if (pick.reason === 'random') return '由中文维基百科随机抽取';
		const source = pick.reason === 'topic' ? '匹配你的主题「' + session.domainName(pick.topic!) + '」'
			: '来自《' + (pick.originTitle || '词条 #' + pick.origin) + '》的' + reasons[pick.reason];
		return pick.kind === 'cross' && pick.domain ? source + '，延伸到' + session.domainName(pick.domain) : source;
	}

	async function persist(context: DailyContext, items: Candidate[]) {
		const warning = await saveIssue(context,items,controller.signal);
		if (warning) note = warning;
	}

	async function load(retried = false) {
		controller.abort();
		controller = new AbortController();
		const { signal } = controller;
		loading = true;
		error = note = '';
		undo = undefined;
		pool = [];
		skipped.clear();
		try {
			const issue = await loadIssue(categories,signal);
			picks = issue.picks;
			pool = issue.pool;
			note = issue.note;
			ctx = issue.data;
		} catch (err) {
			if (signal.aborted) return;
			if (!retried && err instanceof ApiError && err.status === 409) return void load(true);
			error = err instanceof ApiError || (err instanceof Error && !(err instanceof TypeError) && !(err instanceof DOMException))
				? err.message : '暂时无法加载百科内容。请检查网络或稍后重试。';
		} finally {
			if (!signal.aborted) loading = false;
		}
	}

	async function feedback(target: string, action: string | null) {
		const result = await api.post<{previous: string | null}>(endpoint + '/feedback',{target,action},controller.signal);
		if (ctx) {
			if (action === 'hide' || action === 'reduce') ctx.profile.rules[target] = action;
			else delete ctx.profile.rules[target];
		}
		return result.previous;
	}

	async function change(index: number, action: Action) {
		if (!ctx || busy) return;
		busy = true;
		note = '';
		const item = picks[index];
		const { signal } = controller;
		try {
			const exclude = new Set([...skipped, ...blocked(ctx.profile)]);
			const rules = {...ctx.profile.rules};
			const reduce = reduction(item);
			if (action === 'reduce' && reduce) rules[reduce] = 'reduce';
			let next = replaceOne(picks,index,pool,exclude,rules);
			if (next === picks) {
				const refreshed = await candidatePool(ctx,categories,signal,new Set([...exclude,...picks.map(p=>p.pageid)]));
				signal.throwIfAborted();
				pool = refreshed;
				next = replaceOne(picks,index,pool,exclude,rules);
			}
			if (next === picks) {
				if (action === 'swap') { note = '暂时没有其他可换的词条。'; return; }
				next = picks.filter(p=>p.pageid!==item.pageid);
			}
			const reversal: Undo = {before:picks,id:item.pageid,action};
			if (action === 'like') {
				const view = await preview(item.pageid,signal);
				if (view.ambiguous || view.redirect || !view.entry.summary) throw new Error('没有可收藏的导言。');
				const category = categoryEvidence(view.categories,categories)?.category;
				await api.post('/api/directory',{...view.entry,category,favorite:true},signal);
				note = '已加入目录并标记为特别喜欢。';
			} else if (action === 'hide' || action === 'reduce') {
				const target = action === 'hide' ? 'page:' + item.pageid : reduction(item);
				if (!target) return;
				reversal.target = target;
				reversal.prior = await feedback(target,action);
				note = action === 'hide' ? '已隐藏这篇词条。' : '已降低这个来源在后续推荐中的权重。';
			} else note = '已换一篇，其余位置保持不变。';
			skipped.add(item.pageid);
			undo = reversal;
			picks = next;
			await persist(ctx,next);
		} catch (err) {
			if (!signal.aborted) note = err instanceof ApiError && err.status === 409
				? '推荐已更新，请重新加载。' : '操作未全部完成，请重新加载以核对。';
		} finally { busy = false; }
	}

	async function revert() {
		if (!undo || !ctx || busy) return;
		busy = true;
		try {
			if (undo.action === 'like') await api.del('/api/directory/' + undo.id);
			if (undo.target) await feedback(undo.target,undo.prior ?? null);
			skipped.delete(undo.id);
			picks = undo.before;
			undo = undefined;
			await persist(ctx,picks);
			note = '已撤销。';
		} catch { note = '未能完整撤销，请重新加载以核对。'; }
		finally { busy = false; }
	}

	onMount(() => {
		void load();
		const stopWatching = watchIssueDay(() => busy || loading || error ? undefined : ctx, () => void load());
		return () => {
			controller.abort();
			stopWatching();
		};
	});
</script>

<svelte:head><title>今日推荐 · Curiosity</title></svelte:head>
<div class="page">
	<main class="main-col">
		<header class="page-head">
			<div class="date-line">{ctx?.date ?? 'Curiosity'} · Daily picks</div>
			<h1 class="page-title">今日推荐</h1>
			{#if ctx && !loading && !error}
				<p class="page-lead">
					{#if ctx.profile.cold_start}先随意读读，或<a class="text-link" href="/settings#profile">选几个兴趣</a>。{/if}
					{#if ctx.retain_daily}已保留今天的推荐顺序。{:else}今天的顺序仅在本次使用期间保留。{/if}
				</p>
			{/if}
		</header>
		{#if loading}
			<div class="loading-block" role="status">正在整理今天的词条…</div>
		{:else if error}
			<div class="status-banner" role="alert">{error}
				<button class="text-link" onclick={() => load()}>重试</button>
				<a href="/journey">打开我的目录</a>
				{#if deviceOnly}<a href="/search?offline=1">离线选读</a>{/if}
			</div>
		{:else if ctx}
			{#if note}
				<div class="notice" role="status">
					{note}
					{#if undo}<button class="text-link" disabled={busy} onclick={revert}>撤销</button>{/if}
					<button class="text-link" disabled={busy} onclick={() => load()}>重新加载</button>
				</div>
			{/if}
			{#if picks.length < ctx.preferences.daily_count}
				<p class="muted small">当前有 {picks.length} 篇可读，已跳过重复、收藏和隐藏的词条。</p>
			{/if}
			{#each picks as pick, i (pick.pageid)}
				<article data-kind={pick.kind}>
					<div class="kicker"><span>{String(i+1).padStart(2,'0')}</span>{labels[pick.kind]}</div>
					<h2><a href={'/article/' + pick.pageid} onclick={e=>trail.link(e,pick.pageid,'daily')}>{pick.title} →</a></h2>
					{#if pick.summary}<p>{pick.summary}</p><WikiNotice />{/if}
					<p class="small muted">{why(pick)} · <a href={'https://zh.wikipedia.org/?curid=' + pick.pageid} target="_blank" rel="noreferrer">维基百科原文 ↗</a></p>
					<div class="feedback">
						<button disabled={busy} onclick={() => change(i,'like')}>☆ 喜欢并收藏</button>
						{#if reduction(pick)}
							<button disabled={busy || !!ctx.profile.rules[reduction(pick)!]} onclick={() => change(i,'reduce')}>
								{ctx.profile.rules[reduction(pick)!] ? '已减少此类' : '减少此类'}
							</button>
						{/if}
						<button disabled={busy} onclick={() => change(i,'hide')}>不感兴趣</button>
						<button disabled={busy} onclick={() => change(i,'swap')}>换一篇 ↻</button>
					</div>
				</article>
			{/each}
			<a class="text-link" href="/settings#preferences">调整推荐比例与保存设置 →</a>
		{/if}
		{#if ctx && session.prefs?.history_enabled && !loading && !error}
			<BridgePicks daily profile={ctx.profile}/>
		{/if}
		{#if session.prefs?.history_enabled && session.prefs.weekly_digest}<JourneyReport compact />{/if}
	</main>
	<aside class="rail" aria-label="推荐说明">
		<section class="rail-block">
			<div class="rail-title"><span>今天的选篇</span></div>
			{#if ctx && !error && !loading}
				{#each Object.entries(labels) as [key, label]}
					<div class="stat"><span>{label}</span><strong>{picks.filter(p=>p.kind === key).length}</strong></div>
				{/each}
			{/if}
			<p class="rail-note">跨领域选篇会标出与原兴趣的联系。有些来源暂时不可用时，会用其他来源补足。</p>
		</section>
		<a class="text-link" href="/settings#profile">查看兴趣依据 →</a>
	</aside>
</div>
<style>
	article { position: relative; border-top: 1px solid var(--border-strong); padding: 26px 0; overflow-wrap: anywhere; }
	article:first-of-type { border-top: 3px solid var(--accent); }
	.kicker { display: flex; gap: 10px; align-items: center; color: var(--accent-deep); font-weight: 750; font-size: 13px; }
	.kicker span { font: italic 22px var(--display); }
	h2 { font-size: clamp(22px, 2vw, 27px); margin: 10px 0; }
	article:first-of-type h2 { font-size: clamp(26px, 3vw, 36px); }
	p { margin: 10px 0; }
	a:hover,button:hover { color: var(--accent-deep); text-decoration: underline; }
	.feedback,.notice,.stat { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 20px; font-size: 14px; }
	.feedback button { min-height: 40px; }
	.feedback button:first-child { color: var(--accent-deep); font-weight: 700; }
	.feedback button:last-child { margin-left: auto; }
	button:disabled { opacity: .55; cursor: default; }
	.stat { justify-content: space-between; margin: 10px 0; }
	.notice { position: sticky; z-index: 10; top: 10px; background: var(--accent-soft); color: var(--accent-deep); padding: 12px 16px; border-radius: var(--radius); }
	@media(max-width: 1023px) { .notice { top: calc(64px + env(safe-area-inset-top)); } }
</style>
