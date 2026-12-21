<script lang="ts">
	import { api } from '$lib/api';
	import { session } from '$lib/session.svelte';
	import { toast } from '$lib/toast.svelte';
	import { sourceLabels } from '$lib/reading';
	import { pageNames } from '$lib/wiki';
	import { pct } from '$lib/utils';
	import type { DirectoryProfile } from '$lib/types';

	let { profile, refresh }: { profile: DirectoryProfile; refresh: () => Promise<void> } = $props();
	let busy = $state(false);
	let offset = $state(0);
	let names = $state(new Map<number, string>());
	const labels = { saved: '收藏', favorite: '特别喜欢', open: '打开摘要', read: '点击原文' };
	const origins = $derived(profile.origins.slice(offset, offset + 8));

	$effect(() => {
		const unknown = origins.filter(item => !item.title).map(item => item.pageid);
		if (!unknown.length || !session.prefs?.history_enabled) return;
		const controller = new AbortController();
		const signal = controller.signal;
		void api.get<{enabled: boolean}>('/api/directory',signal).then(async data => {
			if (!data.enabled) return;
			const result = await pageNames(unknown, signal);
			if (!signal.aborted) names = result;
		}).catch(() => { /* Numeric source links remain usable. */ });
		return () => controller.abort();
	});

	async function restore(target: string) {
		busy = true;
		try {
			await api.post('/api/recommendations/directory/feedback', {target,action:null});
			session.resetDaily();
			await refresh();
		} catch { toast.show('未能恢复此项。'); }
		finally { busy = false; }
	}

	async function toggle(pageid: number, excluded: boolean) {
		if (busy) return;
		busy = true;
		try {
			await api.patch('/api/directory/interest/' + pageid, {excluded});
			session.resetDaily();
			await refresh();
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '修改失败');
		} finally { busy = false; }
	}
</script>

<section aria-label="兴趣依据">
	<h3>哪些词条影响了推荐？</h3>
	<p class="small muted">
		收藏从 1 分起，特别喜欢从 3 分起，每 30 天减半。只更新摘要不会加分。
		{#if session.prefs?.history_enabled}最近 500 条记录中，搜索、关联跳转和点击原文提供较弱的信号。同一页只取最强一次，有收藏时优先用收藏。{/if}
		领域滑块 50 为中性，排除后权重归零。缺少明确分类的词条仍可通过页面链接延伸。
	</p>
	{#if origins.length}
		<div class="heading">
			<span>未分类占比 {pct(profile.unclassified_share)}</span>
			{#if profile.origins.length > 8}
				<button class="text-link" onclick={() => offset = offset + 8 < profile.origins.length ? offset + 8 : 0}>换一组 ↻</button>
			{/if}
		</div>
		{#each origins as item (item.pageid)}
			<div class="signal">
				<div>
					<a href={'/article/' + item.pageid}>{item.title || names.get(item.pageid) || '词条 #' + item.pageid}</a>
					<div class="small muted">{labels[item.signal]}{item.source ? ' · ' + sourceLabels[item.source] : ''}
						· {item.domain ? session.domainName(item.domain) + '（分类 ' + item.category + '）' : '未分类'}
						{#if item.reduced} · 已减少{/if}
					</div>
				</div>
				<strong>{item.weight.toFixed(2)}</strong>
				<button class="text-link" disabled={busy} onclick={() => toggle(item.pageid, !item.excluded)}>{item.excluded ? '恢复' : '排除'}</button>
			</div>
		{/each}
	{:else}
		<p class="small muted">目前没有词条影响推荐。也可以在下方直接选择起步兴趣。</p>
	{/if}
	{#if Object.keys(profile.rules).length}
		<details>
			<summary>管理已隐藏、减少或排除的来源（{Object.keys(profile.rules).length}）</summary>
			{#each Object.entries(profile.rules) as [target,action]}
				<div class="signal">
					<div>{action === 'hide' ? '隐藏' : action === 'reduce' ? '减少' : '排除'} ·
						{#if target.startsWith('topic:')}{session.domainName(target.slice(6))}
						{:else}<a href={'/article/'+target.split(':')[1]}>词条 #{target.split(':')[1]}</a>{/if}
					</div>
					<button class="text-link" disabled={busy} onclick={() => restore(target)}>恢复</button>
				</div>
			{/each}
		</details>
	{/if}
</section>
<style>
	section { padding: 18px 0; border-block: 1px solid var(--border-strong); margin-bottom: 20px; }
	h3 { margin-bottom: 10px; font-size: 18px; }
	.heading, .signal { display: flex; align-items: center; gap: 14px; padding: 12px 0; font-size: 14px; }
	.heading { justify-content: space-between; color: var(--secondary); }
	.signal { border-top: 1px solid var(--border); }
	.signal > div { flex: 1; min-width: 0; overflow-wrap: anywhere; }
	strong { font-variant-numeric: tabular-nums; }
	a { font-weight: 750; }
	a:hover { text-decoration: underline; }
</style>
