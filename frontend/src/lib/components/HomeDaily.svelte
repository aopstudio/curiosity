<script lang="ts">
	import { onMount } from 'svelte';
	import { session } from '$lib/session.svelte';
	import { trail } from '$lib/trail.svelte';
	import { loadIssue, watchIssueDay } from '$lib/issue';
	import type { Candidate, DailyContext } from '$lib/daily';
	let { savedIds }: {savedIds:Set<number>} = $props();
	let picks = $state.raw<Candidate[]>([]);
	let busy = $state(true);
	let day: Pick<DailyContext, 'date' | 'timezone'> | undefined;
	let root:HTMLElement;
	const labels = { interest:'兴趣延伸', cross:'跨领域', random:'随机发现' };
	const controller = new AbortController();
	const visible = $derived(picks.filter(p=>!savedIds.has(p.pageid)).slice(0,3));
	async function load() {
		busy=true;
		try {
			const issue=await loadIssue(session.taxonomy?.category_labels ?? {},controller.signal);
			if (controller.signal.aborted) return;
			day={date:issue.data.date,timezone:issue.data.timezone};
			picks=issue.picks;
		} catch {
			day=undefined;
			picks=[];
		}
		finally { busy=false; }
	}
	onMount(()=>{
		// Keep random discovery and the reader's own map ahead of optional network work.
		let timer:ReturnType<typeof setTimeout>;
		const observer=new IntersectionObserver(([entry])=>{
			if (!entry.isIntersecting) return;
			observer.disconnect();
			timer=setTimeout(load,700);
		});
		observer.observe(root);
		const stopWatching=watchIssueDay(()=>busy ? undefined : day, ()=>void load());
		return ()=>{observer.disconnect();clearTimeout(timer);controller.abort();stopWatching();};
	});
</script>

<section bind:this={root} aria-label="为你推荐">
	<header><h2>为你推荐</h2><a class="text-link" href="/for-you">查看全部 →</a></header>
	{#if busy}<p class="small muted">正在整理今日推荐…</p>
	{:else if visible.length}
		<div>
			{#each visible as pick,i}
				<a href={'/article/'+pick.pageid} onclick={e=>trail.link(e,pick.pageid,'daily')}>
					<small>0{i+1}　{labels[pick.kind]}</small>
					<strong>{pick.title} →</strong>
				</a>
			{/each}
		</div>
	{:else}
		<p class="small muted">暂时没有可展示的推荐。<a class="text-link" href="/for-you">打开今日推荐</a></p>
	{/if}
</section>

<style>
	section { margin-top:32px; border-top:1px solid var(--border-strong); padding-top:22px; }
	header { display:flex; justify-content:space-between; align-items:center; font-size:14px; margin-bottom:14px; }
	h2 { font-size:20px; font-weight:800; }
	div { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:18px; }
	div a { padding:12px 0 18px; border-top:2px solid var(--accent); }
	small { display:block; color:var(--secondary); margin-bottom:5px; }
	strong { font:750 19px/1.5 var(--serif); }
	a:hover { color:var(--accent-deep); text-decoration:underline; }
	@media(max-width:620px) { div { grid-template-columns:1fr; gap:0; } div a { border-top:1px solid var(--border); } }
</style>
