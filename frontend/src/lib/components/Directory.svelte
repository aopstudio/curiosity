<script lang="ts">
	import { eventId, journal } from '$lib/journal.svelte';
	import WikiNotice from '$lib/components/WikiNotice.svelte';
	import JourneyReport from './JourneyReport.svelte';
	import HomeSky from './HomeSky.svelte';
	import HomeDaily from './HomeDaily.svelte';
	import NearStars from './NearStars.svelte';
	import TrailNav from './TrailNav.svelte';
	import { trail, type PageRef } from '$lib/trail.svelte';
	import ArticlePreview from './ArticlePreview.svelte';
	import ReadingShelf from './ReadingShelf.svelte';
	import { localEntry, localLinks } from '$lib/readingShelf';
	import { discover } from '$lib/discover';
	import TopicLinks from './TopicLinks.svelte';
	import KnowledgeMap from './KnowledgeMap.svelte';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, ApiError, deviceOnly } from '$lib/api';
	import { session } from '$lib/session.svelte';
	import { toast } from '$lib/toast.svelte';
	import { resolveTopics, categoryEvidence, search, random, preview, describe, illustration, type Illustration, type Entry, type Saved, type Hit } from '$lib/wiki';

	const path = page.url.pathname || '/';
	const library = path === '/journey';
	const exploring = path === '/explore';
	const focus = exploring ? Number(page.url.searchParams.get('focus')) : 0;
	const origin = focus && trail.current?.pageid === focus ? trail.current : undefined;
	const detail = path.startsWith('/article/') || !!focus;
	const graphFirst = !!focus || page.url.searchParams.has('graph');
	let visit: PageRef | undefined;
	let steps = $state<PageRef[]>([]);
	let image = $state<Illustration | null>(null);
	const query = page.url.searchParams.get('q')?.trim() || '';
	const home = path === '/' && !query;
	const localMode = deviceOnly && (path === '/search' || detail) && page.url.searchParams.get('offline') === '1';
	const heading = library ? '我的目录' : localMode ? (detail ? '离线阅读' : '本机阅读') : graphFirst ? '沿着关联探索' : detail ? '词条摘要' :
		path === '/search' ? '搜索维基百科' : path === '/explore' ? '探索新主题' : '今天想了解什么？';
	let input = $state(query);
	let saved = $state<Saved[]>([]);
	let filter = $state('');
	let likedOnly = $state(false);
	let online = $state(false);
	const filtered = $derived(saved.filter(item => (!likedOnly || item.favorite) &&
		[item.title, item.summary, item.description, item.qid, item.category].some(value =>
			value?.toLocaleLowerCase().includes(filter.trim().toLocaleLowerCase()))));
	let hits = $state<Hit[]>([]);
	let entry = $state<Entry | null>(null);
	let categories = $state<string[]>([]);
	let links = $state<string[]>([]);
	let loading = $state(true);
	let busy = $state(false);
	let aiEnabled = $state(false);
	let legacy = $state(false);
	let error = $state('');
	let reread = $state(0);
	const localCopy = $derived(home && error && saved.length ? saved[reread % saved.length] : null);
	let reason = $state('');
	const lifetime = new AbortController();
	let controller = new AbortController();
	const current = $derived(saved.find(i => i.pageid === entry?.pageid));
	const topics = $derived((session.taxonomy?.domains || []).filter(d => !session.prefs?.excluded_domains.includes(d.id)));
	const wiki = (id: number) => 'https://zh.wikipedia.org/?curid=' + id;
	const lookup = (q: string) => '/search?' + (localMode ? 'offline=1&' : '') + 'q=' + encodeURIComponent(q);
	const external = 'https://zh.wikipedia.org/wiki/Special:Search?search=' + encodeURIComponent(query);

	let linkRequest: AbortController | undefined;
	async function openArticle(event: MouseEvent, title: string) {
		if (!entry || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
		event.preventDefault();
		linkRequest?.abort();
		linkRequest = new AbortController();
		const signal = AbortSignal.any([controller.signal, linkRequest.signal]);
		const from = entry.pageid;
		const href = (event.currentTarget as HTMLAnchorElement).href;
		try {
			const [target] = await resolveTopics([title], 0, signal);
			if (signal.aborted) return;
			if (target) {
				trail.plan(target.pageid, 'related', from);
				await goto('/article/' + target.pageid);
				return;
			}
		} catch {
			if (signal.aborted) return;
		}
		window.location.assign(href);
	}

	async function reloadDirectory(signal?: AbortSignal) {
		const result = await api.get<{items: Saved[]; enabled: boolean; ai_enabled?: boolean}>('/api/directory', signal).catch(err => {
			if (err instanceof ApiError && err.status === 404) return null;
			throw err;
		});
		signal?.throwIfAborted();
		legacy = !result;
		if (!result) return true;
		aiEnabled = !!result.ai_enabled;
		saved = result.items;
		return result.enabled;
	}

	async function load() {
		controller.abort();
		controller = new AbortController();
		const { signal } = controller;
		visit = undefined;
		loading = true;
		error = '';
		reason = '';
		hits = [];
		links = [];
		categories = [];
		image = null;
		const restore = home && trail.restoring && !entry ? trail.home : undefined;
		trail.restoring = false;
		const id = restore ?? (focus || Number(page.params.id));
		try {
			const enabled = await reloadDirectory(signal);
			signal.throwIfAborted();
			online = enabled && !localMode;
			if (library) return;
			if (localMode) {
				if (!detail) return;
				entry = localEntry(id,saved) ?? null;
				if (!entry) throw new Error('本机没有这篇摘要，请联网后重试。');
				visit = trail.visit(entry, undefined, eventId());
				steps = trail.steps;
				session.record(visit, 'open', localLinks(id).map(p=>p.title), undefined, true);
				return;
			}
			if (!enabled) throw new Error('当前站点已关闭联网检索。');
			if (!navigator.onLine && (detail || home || query || path !== '/search'))
				throw new Error('当前设备已离线，联网后可获取新词条。');

			if (detail || home) {
				if (detail && (!Number.isSafeInteger(id) || id < 1)) throw new Error('这是旧版链接，请按标题重新搜索。');
				const result = home && !restore
					? await discover(await random(signal), entry?.pageid, signal, preview)
					: await preview(id, signal);
				signal.throwIfAborted();
				entry = result.entry;
				if (home) trail.home = entry.pageid;
				if (!home) {
					if (origin && trail.current?.pageid === entry.pageid) {
						visit = origin;
					} else {
						visit = trail.visit(entry, undefined, eventId());
						session.record(visit, 'open', result.links, categoryEvidence(result.categories,session.taxonomy?.category_labels)?.domain,
							result.moreLinks);
					}
				}

				steps = trail.steps;
				if (result.imageName) {
					void illustration(result.imageName, signal).then(value => {
						if (!signal.aborted) image = value;
					}).catch(() => { /* 图片不可用时保留纯文字布局。 */ });
				}
				categories = result.categories;
				links = result.links;
				if (entry.qid) {
					void describe(entry.qid, signal).then(description => {
						if (!signal.aborted && entry) entry.description = description;
					}).catch(() => { /* 页面已切换 */ });
				}
			} else if (query) {
				reason = '维基百科实时搜索 · ' + query;
				hits = await search(query, signal);
			} else if (path !== '/search') {
				reason = '随机发现 · 中文维基百科';
				hits = await random(signal);
			}
		} catch (err) {
			if (signal.aborted) return;
			online = false;
			entry = detail ? (deviceOnly ? localEntry(id,saved) : saved.find(i => i.pageid === id)) ?? null : null;
			error = entry ? (entry.adapted ? '暂时无法更新，以下为离线选读。' : '暂时无法更新，以下为个人目录中保存的摘要。') :
				err instanceof DOMException && err.name === 'TimeoutError' ? '连接中文维基百科超时，请检查网络后重试。' :
				err instanceof Error && !(err instanceof TypeError || err instanceof DOMException || err instanceof SyntaxError)
					? err.message : '暂时无法访问中文维基百科，请检查网络后重试。';
		} finally {
			if (!signal.aborted) loading = false;
		}
	}

	function readHome() {
		if (error || !entry) return;
		if (!visit) {
			visit = trail.visit(entry, 'random', eventId());
			session.record(visit, 'open', links, categoryEvidence(categories, session.taxonomy?.category_labels)?.domain);
		}
		session.record(visit, 'read');
	}

	async function change(item: Entry, action: 'save' | 'favorite' | 'remove') {
		if (busy) return;
		busy = true;
		try {
			if (action === 'remove') await api.del('/api/directory/' + item.pageid);
			else {
				const { pageid, title, qid, description, summary, revision } = item;
				const category = online && !error && item.pageid === entry?.pageid
					? categoryEvidence(categories, session.taxonomy?.category_labels)?.category
					: saved.find(s => s.pageid === pageid)?.category;
				await api.post('/api/directory', { pageid, title, qid, description, summary, revision, category,
					...(item.adapted ? {adapted:true} : {}),
					favorite: action === 'favorite' ? !saved.find(s => s.pageid === pageid)?.favorite : !!current?.favorite });
			}
			await reloadDirectory();
			toast.show(action === 'remove' ? '已从个人目录移除' : '已更新个人目录');
		} catch (e) { toast.show(e instanceof Error ? e.message : '保存失败'); }
		finally { busy = false; }
	}

	onMount(() => {
		const initial = load();
		const signal = lifetime.signal;
		if (session.prefs?.history_enabled && (home || (detail && !journal.loaded))) {
			void Promise.all([initial,journal.refresh(session.prefs,signal)]).then(()=>{
				if (home && online && session.prefs?.history_enabled && !journal.failed && !signal.aborted)
					void journal.enrich(session.taxonomy?.category_labels ?? {},signal,50);
			});
		}
		return () => { controller.abort(); lifetime.abort(); };
	});
</script>

<svelte:head><title>{entry?.title || heading} · Curiosity</title></svelte:head>
<div class={['index-page',{home}]}>
	{#if home}
		<header class="welcome">
			<h1>{heading}</h1>
			<p>读一篇词条，沿着链接点亮知识星图。</p>
		</header>
	{:else}
	<header class="daily-heading">
		<h1>{heading}</h1>
		<span>{library ? '仅自己可见 · ' + saved.length + ' 篇摘要' : localMode ? '离线选读与个人收藏' : '中文维基百科 × Wikidata'}</span>
	</header>
	{/if}
	{#if !detail && !library}
		<form class="search-box" onsubmit={(e) => { e.preventDefault(); const q = input.trim(); if (q) void (q === query ? load() : goto(lookup(q))); }}>
			<input type="search" required maxlength="100" bind:value={input} aria-label={localMode ? '搜索离线选读和收藏' : '搜索维基百科'}
				placeholder={localMode ? '搜索选读或收藏，例如月球' : '搜索词条，例如量子力学'} />
			<button class="btn btn--primary btn--sm">搜索</button>
		</form>
		<p class="small muted query-note">
			<span>{localMode ? '只在本机搜索。' : '设备直连维基百科。'}{session.prefs?.history_enabled ? '正在保存探索历史。' : '探索历史已关闭。'}</span>
			<span><a class="text-link" href="/settings#data">隐私设置</a>
				{#if deviceOnly} · <a class="text-link" href={localMode ? '/search' : '/search?offline=1'}>{localMode ? '在线搜索' : '离线选读'}</a>{/if}
			</span>
		</p>
		{#if exploring}<a class="text-link" href="/">随机读一篇 ↗</a>{/if}
		{#if !home && !query && !localMode}
			<div class="chip-row">{#each topics as d}<a class="chip" href={lookup(d.name)}>{d.name}</a>{/each}</div>
		{/if}
	{/if}
	{#if legacy}
		<p class="status-banner" role="alert">当前仍连接旧版后端。可实时浏览，个人目录需要新版后端才能使用。</p>
	{/if}
	{#if error}
		<div class="status-banner" role="alert">{error}
			<div class="retry">
				{#if localMode && detail}<a href={'/article/'+page.params.id}>获取最新摘要</a>
				{:else}<button class="text-link" onclick={load}>重试</button>{/if}
				{#if !library}<a href="/journey">打开我的目录</a>{/if}
				{#if !library && !home && !localMode}<a href={detail && (focus || Number(page.params.id)) > 0 ? wiki(focus || Number(page.params.id)) : external} target="_blank" rel="noreferrer">前往维基百科 ↗</a>{/if}
			</div>
		</div>
	{/if}
	{#if home}
		<div class="discovery">
			{#if localCopy}
			<section aria-label="重读收藏">
				<div class="actions">
					<h2>重读收藏</h2>
					{#if saved.length > 1}
						<button class="text-link" disabled={busy} onclick={() => reread++}>换一篇 ↻</button>
					{/if}
				</div>
				{#key localCopy.pageid}
					<ArticlePreview entry={localCopy} current={localCopy} image={null} onRead={()=>{}} {busy} {legacy} {change} />
				{/key}
			</section>
			{:else if error && deviceOnly}
				<ReadingShelf {saved} compact />
			{:else if !error}
			<section aria-label="随机发现">
				<div class="actions"><h2>随机发现</h2><button class="text-link" disabled={busy || loading} onclick={load}>换一篇 ↻</button></div>
				{#if loading}
					<div class="loading-block" role="status">正在查询…</div>
				{:else if entry}
					{#key entry.pageid}
						<ArticlePreview home onRead={readHome} onContinue={e=>{if(entry) trail.link(e, entry.pageid, 'random');}} {image} {entry} {current} {busy} {legacy} {change} />
						<NearStars compact {entry} {links} {saved} />
					{/key}
				{/if}
			</section>
			{/if}
			<HomeSky {saved} />
		</div>
		{#if online && !legacy && entry}<HomeDaily savedIds={new Set(saved.map(s=>s.pageid))} />{/if}
	{:else if loading}
		<div class="loading-block" role="status">{library ? '正在打开目录…' : '正在查询…'}</div>
	{:else if deviceOnly && !library && !detail && (localMode || error)}
		<ReadingShelf {saved} {query} />
	{:else if library}
		{#if session.prefs?.history_enabled && !error}
			<div class="actions">
				<a class="text-link" href="/explore">我的知识星图 →</a>
				<a class="text-link" href="/explore?view=paths">全部探索路径 →</a>
			</div>
			{#key saved}<JourneyReport {saved} {online} />{/key}
		{:else if !error}
			<p class="small muted">探索历史已关闭。<a class="text-link" href="/settings#data">管理历史与隐私</a> · <a class="text-link" href="/settings#profile">查看兴趣偏好</a></p>
		{/if}
		{#if saved.length}
			<div class="shelf">
				<input type="search" class="input" aria-label="搜索我的收藏" placeholder="搜索收藏中的标题、分类或摘要" bind:value={filter} />
				<label><input type="checkbox" class="check" bind:checked={likedOnly} /> 只看特别喜欢</label>
			</div>
			<p class="small muted" role="status">找到 {filtered.length} 篇{#if filtered.some(item=>!item.adapted)} · <WikiNotice />{/if}</p>{/if}
		{#each filtered as item (item.pageid)}
			<article>
				<h2><a href={'/article/' + item.pageid} onclick={e => trail.link(e, item.pageid, 'directory')}>{item.favorite ? '★ ' : ''}{item.title}</a></h2>
				<p>{item.summary}</p>
				{#if item.adapted}<WikiNotice adapted />{/if}
				<div class="actions">
					<a class="text-link" href={wiki(item.pageid)} target="_blank" rel="noreferrer">维基百科全文 ↗</a>
					{#if item.revision}<a class="text-link" href={'https://zh.wikipedia.org/w/index.php?oldid=' + item.revision} target="_blank" rel="noreferrer">收藏版本</a>{/if}
					<button disabled={busy} onclick={() => change(item, 'favorite')}>{item.favorite ? '取消特别喜欢' : '特别喜欢'}</button>
					<button disabled={busy} onclick={() => change(item, 'remove')}>移除</button>
				</div>
			</article>
		{:else}
			{#if saved.length}
				<p>没有符合条件的收藏。<button class="text-link" onclick={() => { filter = ''; likedOnly = false; }}>清除筛选</button></p>
			{:else if !error && !legacy}<p>还没有收藏。打开词条摘要，点击「加入目录」就能留在这里。</p><a class="btn btn--primary" href="/search">去搜索</a>{/if}
		{/each}
	{:else if entry}
		{#if steps.length}<TrailNav {steps} {exploring} offline={localMode} />{/if}
		{#if graphFirst && !error}<NearStars {entry} {links} {saved} />{/if}
		<ArticlePreview onRead={() => { if (visit && !error) void session.record(visit, 'read'); }} {image} {entry} {current} {busy} {legacy} {change} />
		{#if deviceOnly && !online}
			{#if localMode}<a class="text-link" href={'/article/'+entry.pageid}>获取最新摘要</a>{/if}
			{#if localLinks(entry.pageid).length}
				<h2 class="related">离线关联</h2>
				<div class="chip-row">
					{#each localLinks(entry.pageid) as item}
						<a class="chip" href={'/article/'+item.pageid+'?offline=1'}
							onclick={e=>trail.link(e,item.pageid,visit?'related':'direct',visit?.pageid)}>{item.title} →</a>
					{/each}
				</div>
			{/if}
		{/if}
		{#if !graphFirst && online && !error}<NearStars {entry} {links} {saved} />{/if}
		{#if online && !error}<TopicLinks {links} {entry} enabled={aiEnabled} />{/if}
		{#if (entry.qid || categories.length) && online && !error}
			<h2>知识图谱</h2>
			<KnowledgeMap {entry} {categories} {links} />
		{/if}
		{#if links.length}
			<h2>维基百科页面链接</h2>
			<div class="chip-row">{#each links as title}<a class="chip" href={'https://zh.wikipedia.org/wiki/' + encodeURIComponent(title.replaceAll(' ', '_'))} onclick={e => openArticle(e, title)}>{title}</a>{/each}</div>
		{/if}
	{:else if !error && reason}
		<div class="actions"><h2>{reason}</h2>{#if !query}<button class="text-link" onclick={load}>换一批 ↻</button>{/if}</div>
		{#if hits.some(hit => hit.snippet)}<p><WikiNotice kind="搜索结果" /></p>{/if}
		{#each hits as hit}
			<article>
				<h2><a href={'/article/' + hit.pageid} onclick={e => trail.link(e, hit.pageid, query ? 'search' : 'random')}>{hit.title}</a></h2>
				{#if hit.snippet}<p>{hit.snippet}</p>{/if}
				<div class="actions">
					<a class="text-link" href={'/article/' + hit.pageid} onclick={e => trail.link(e, hit.pageid, query ? 'search' : 'random')}>查看摘要 →</a>
					<a href={wiki(hit.pageid)} target="_blank" rel="noreferrer">维基百科全文 ↗</a>
					{#if saved.some(s => s.pageid === hit.pageid)}<span>已收藏</span>{/if}
				</div>
			</article>
		{:else}<p>没有匹配的结果，换个关键词试试。</p>{/each}
	{/if}
</div>

<style>
	.query-note { display:flex; flex-wrap:wrap; gap:4px 8px; }
	.retry { margin-top:5px; display:flex; flex-wrap:wrap; align-items:center; gap:6px 18px; }
	.retry a, .retry button { font-weight:650; padding:5px 0; color:var(--accent-deep); }
	.related { margin-top:24px; }
	.index-page.home { max-width:1180px; }
	.welcome { margin-bottom:22px; }
	.welcome h1 { font-size:clamp(25px,3.5vw,38px); }
	.welcome p { font-size:15px; margin:8px 0 0; }
	.home .search-box { border:1px solid var(--border-strong); background:var(--card); padding:8px 10px 9px 18px; }
	.home .search-box input { font:500 16px var(--sans); }
	.discovery { display:grid; grid-template-columns:minmax(0,1fr) minmax(270px,33%); gap:clamp(24px,3.8vw,54px); }
	.discovery .actions { margin:16px 0; }
	@media(max-width:1030px) {
		.discovery { grid-template-columns:minmax(0,1fr); gap:12px; }
		.welcome p { font-size:14px; }
	}

	.shelf { display: flex; flex-wrap: wrap; align-items: center; gap: 12px 22px; }
	.shelf input[type="search"] { flex: 1 1 260px; min-width: 0; }
	.shelf label { display: inline-flex; gap: 8px; align-items: center; font-size:14px; }
	.index-page { max-width: 920px; margin: auto; padding: clamp(18px,4vw,52px) clamp(16px,4vw,48px) 120px; overflow-wrap: anywhere; }
	h1 { font-size: clamp(21px,3vw,28px); font-weight: 850; }
	h2 { font-weight: 800; font-size: 20px; line-height: 1.45; }
	article { background: var(--card); border: 2px solid var(--border); border-radius: 20px; padding: clamp(16px,3vw,26px); margin: 16px 0; }
	p { margin: 12px 0; color: var(--secondary); }
	.actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px 20px; margin-top: 16px; font-weight: 650; font-size: 14px; }
	.actions h2 { margin-right: auto; }
	.chip-row { margin: 18px 0 30px; }
	.chip { white-space: normal; max-width: 100%; }
	.search-box input { min-width: 0; }
	a:hover, button:not(.btn):hover { text-decoration: underline; }
</style>
