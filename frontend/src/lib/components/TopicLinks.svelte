<script lang="ts">
	import { trail } from '$lib/trail.svelte';
	import { onMount } from 'svelte';
	import { api } from '$lib/api';
	import { readingTopics, excerpt, resolveTopics, type Entry, type Topic } from '$lib/wiki';

	let { entry, enabled, links }: { links: string[]; entry: Entry; enabled: boolean } = $props();
	let topics = $state<Topic[]>([]);
	const pageSize = 8;
	let page = $state(0);
	const pageCount = $derived(Math.ceil(topics.length / pageSize));
	let suggestions = $state<Topic[]>([]);
	let text = $state('');
	let busy = $state(false);
	let message = $state('');
	const controller = new AbortController();

	async function load() {
		const signal = controller.signal;
		try {
			text = await excerpt(entry.pageid, signal);
		} catch { text = entry.summary; }
		if (signal.aborted) return;
		try {
			topics = await readingTopics(text, links, entry, signal);
		} catch { /* Optional enrichment never blocks the existing graph. */ }
	}
	onMount(() => {
		void load();
		return () => controller.abort();
	});

	async function suggest() {
		if (!enabled || busy || !text) return;
		busy = true;
		message = '';
		try {
			const response = await api.post<{topics: string[]}>('/api/topics/suggest', { title: entry.title, excerpt: text });
			const matches = await resolveTopics(response.topics, entry.pageid, controller.signal);
			suggestions = matches.filter(t => !topics.some(existing => existing.pageid === t.pageid));
			if (!suggestions.length) message = '没有找到可直接阅读的新词条。';
		} catch (err) {
			message = err instanceof Error ? err.message : 'AI 联想暂时不可用';
		} finally { busy = false; }
	}
</script>

{#snippet cards(items: Topic[])}
	<div class="topics">
		{#each items as item}
			<a href={item.ambiguous ? '/search?q=' + encodeURIComponent(item.name) : '/article/' + item.pageid}
				onclick={e => { if (!item.ambiguous) trail.link(e, item.pageid, 'related', entry.pageid); }}>
				{#if item.reason}<small>{item.reason}</small>{/if}
				{item.name} →
				{#if item.ambiguous}<small>有多个含义 · 选择词条</small>{:else if item.title !== item.name}<small>维基词条 · {item.title}</small>{/if}
			</a>
		{/each}
	</div>
{/snippet}

{#if topics.length}
	<section aria-label="延伸阅读">
		<header>
			<h2>延伸阅读</h2>
			{#if pageCount > 1}
				<span aria-live="polite">{page + 1} / {pageCount}</span>
				<button class="text-link" onclick={() => page = (page + 1) % pageCount}>换一组 ↻</button>
			{/if}
		</header>
		<p>从当前词条中找到的相关内容。</p>
		{@render cards(topics.slice(page * pageSize, (page + 1) * pageSize))}
	</section>
{/if}
{#if enabled}
	<section aria-label="AI 联想">
		<h2>AI 联想</h2>
		<p>点击后会将标题和一段公开百科原文发送给站点配置的模型。仅核对词条是否存在，关联由模型推测。</p>
		<button class="btn btn--ghost btn--sm" disabled={busy || !text} onclick={suggest}>{busy ? '正在分析…' : '推荐相关词条'}</button>
		{#if message}<p role="status">{message}</p>{/if}
		{@render cards(suggestions)}
	</section>
{/if}

<style>
	section { margin: 24px 0; }
	header { display:flex; align-items:center; gap:12px; }
	header span { margin-left:auto; color:var(--secondary); font-size:14px; }
	h2 { font-size:20px; font-weight:800; }
	p, small { display:block; color:var(--secondary); font-size:14px; margin:4px 0 12px; }
	.topics { display:flex; flex-wrap:wrap; gap:10px; margin-top:12px; }
	a { flex:1 1 160px; border:2px solid var(--border); border-radius:16px; padding:14px 18px; background:var(--card); color:var(--accent); font-weight:750; }
	a:hover { border-color:var(--accent); }
	small { font-weight:500; margin:0; }
</style>
