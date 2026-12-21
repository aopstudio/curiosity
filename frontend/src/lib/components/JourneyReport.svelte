<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '$lib/api';
	import { session } from '$lib/session.svelte';
	import { sourceLabels, pathTo } from '$lib/reading';
	import { trail } from '$lib/trail.svelte';
	import { pageNames, type Saved } from '$lib/wiki';
	import type { Visit } from '$lib/types';

	type Report = {
		enabled: true; total: number; timezone: string; recent: Visit[];
		week: {start: string; days: number[]; count: number; domains: Record<string, number>};
		edges: {from_pageid: number; pageid: number; count: number}[];
	};
	let { saved = [], online = false, compact = false }: {
		saved?: Saved[]; online?: boolean; compact?: boolean;
	} = $props();
	let report = $state<Report>();
	let failed = $state(false);
	let limit = $state(6);
	let names = $state(new Map<number, string>());
	const weekdays = ['一','二','三','四','五','六','日'];
	const title = (id: number) => names.get(id) ?? '词条 #' + id;
	const label = (date: string) => new Date(date).toLocaleString('zh-CN',{
		timeZone:report?.timezone,month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'
	});
	const controller = new AbortController();

	async function load() {
		const {signal} = controller;
		failed = false;
		try {
			const data = await api.get<Report | {enabled:false}>('/api/journey/directory',signal);
			if (signal.aborted || !data.enabled) return;
			const known = new Map(saved.map(p=>[p.pageid,p.title]));
			names = known;
			report = data;
			if (compact || !online) return;
			const missing = data.recent.flatMap(v => v.from_pageid ? [v.pageid,v.from_pageid] : [v.pageid])
				.filter(id=>!known.has(id));
			const resolved = await pageNames(missing,signal).catch(()=>new Map<number,string>());
			if (!signal.aborted) names = new Map([...known,...resolved]);
		} catch { if (!signal.aborted) failed = true; }
	}
	onMount(() => { void load(); return () => controller.abort(); });
</script>

{#if report}
	<section class={{compact}} aria-label="本周探索">
		<div class="topline">
			<h2>{compact ? '每周发现' : '本周足迹'}</h2>
			<small>{report.week.start} 起 · {report.timezone}</small>
		</div>
		<p>本周打开了 <strong>{report.week.count}</strong> 个不同的词条，累计探索 <strong>{report.total}</strong> 个。</p>
		{#if compact}
			<a class="text-link" href="/journey">回看探索路径 →</a>
		{:else}
			<div class="days" aria-label="按天去重的词条数">
				{#each report.week.days as count, i}
					<div class={{active:count > 0}}><small>周{weekdays[i]}</small><b>{count}</b></div>
				{/each}
			</div>
			{#if report.week.count}
				<div class="domains" aria-label="本周领域分布">
					{#each Object.entries(report.week.domains) as [key,count]}
						<span>{key === 'unknown' ? '未分类' : session.domainName(key)} · {count}</span>
					{/each}
				</div>
				<p class="small muted">分领域统计只用收藏时确认的分类，其余计入未分类。每天、每周分别去重，收藏本身不算打开。</p>
			{/if}
			{#if report.recent.length}
				<details>
					<summary>最近阅读与路径回看</summary>
					<ol>
						{#each report.recent.slice(0,limit) as item,i}
							<li>
								<small>{label(item.timestamp)} · {sourceLabels[item.source]}</small>
								<div class="path">
									{#each pathTo(report.recent,i,names) as step,j}
										{#if j}<span aria-hidden="true">→</span>{/if}
										<a href={'/article/'+step.pageid}
											onclick={e=>trail.resume(e,pathTo(report!.recent,i,names).slice(0,j+1))}>{step.title}</a>
									{/each}
								</div>
							</li>
						{/each}
					</ol>
					{#if report.recent.length > limit}<button class="text-link" onclick={() => limit+=8}>更早的记录 ↓</button>{/if}
				</details>
			{/if}
			{#if report.edges.length}
				<details>
					<summary>我的探索地图</summary>
					<p class="small muted">根据最近 50 次打开绘制。箭头表示你实际走过的方向，数字表示次数。</p>
					{#each report.edges as edge}
						<div class="edge">
							<a href={'/article/'+edge.from_pageid} onclick={e=>trail.link(e,edge.from_pageid,'resume')}>{title(edge.from_pageid)}</a>
							<span>{edge.count} 次 →</span>
							<a href={'/article/'+edge.pageid} onclick={e=>trail.link(e,edge.pageid,'resume')}>{title(edge.pageid)}</a>
						</div>
					{/each}
				</details>
			{/if}
		{/if}
	</section>
{:else if failed}
	<p class="small muted">未能加载回顾。<button class="text-link" onclick={load}>重试</button></p>
{/if}

<style>
	section { margin: 18px 0 26px; border-block: 1px solid var(--border-strong); padding: 18px 0; overflow-wrap:anywhere; }
	.topline, .domains, .path { display:flex; align-items:center; gap: 5px 12px; flex-wrap:wrap; }
	.topline { justify-content:space-between; }
	h2 { font-size: 20px; font-weight: 800; }
	p { margin: 8px 0; }
	small { font-size: 13px; color:var(--secondary); }
	.days { display:grid; grid-template-columns: repeat(7,minmax(0,1fr)); gap:clamp(3px,1vw,10px); margin:14px 0; }
	.days div { text-align:center; background:var(--paper-deep); border-radius:8px; padding:8px 0; }
	.days .active { background:var(--accent-soft); color:var(--accent-deep); }
	b { display:block; font-size:18px; }
	.domains, .path, .edge { font-size:14px; font-weight:650; }
	.domains { color: var(--accent-deep); }
	li { padding: 9px 0; border-top: 1px solid var(--border); }
	summary { cursor: pointer; padding: 9px 0; font-weight: 700; }
	.edge { display: grid; grid-template-columns: minmax(0,1fr) auto minmax(0,1fr); align-items: center; gap:12px; margin: 8px 0; }
	.edge a { padding: 9px 12px; background:var(--card); border:1px solid var(--border-strong); border-radius:10px; }
	.edge span { color:var(--secondary); }
	a { color:var(--accent-deep); }
	a:hover { text-decoration: underline; }
	.compact { margin-top:28px; }
</style>
