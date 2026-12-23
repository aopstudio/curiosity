<script lang="ts">
	import { onDestroy } from 'svelte';
	import { api } from '$lib/api';
	import { journal } from '$lib/journal.svelte';
	import { session } from '$lib/session.svelte';
	import { trail } from '$lib/trail.svelte';
	import { recommendBridges } from '$lib/atlas';
	import { blocked } from '$lib/daily';
	import { briefs, categoryEvidence, resolveTopics, type Hit } from '$lib/wiki';
	import type { DirectoryProfile } from '$lib/types';
	import Icon from './Icon.svelte';

	let { profile, daily=false }: {profile?:DirectoryProfile;daily?:boolean} = $props();
	let busy = $state(false);
	let message = $state('');
	let results = $state.raw<ReturnType<typeof recommendBridges>>([]);
	const controller = new AbortController();
	const labels = $derived(session.taxonomy?.category_labels ?? {});
	const data = $derived(journal.view([],labels));
	const title = (id:number)=>data.byId.get(id)?.title ?? '词条 #'+id;

	async function find() {
		const {signal} = controller;
		if (busy || !session.prefs?.history_enabled) return;
		busy = true;
		message = '';
		results = [];
		try {
			const prefs = profile ?? await api.get<DirectoryProfile>('/api/directory/interest',signal);
			if (daily) {
				await journal.refresh(session.prefs,signal);
				if (!journal.failed) await journal.enrich(labels,signal,50);
			}
			signal.throwIfAborted();
			const atlas = journal.view([],labels);
			if (journal.failed || (journal.partial && !journal.pages.size)) throw new Error();
			if (atlas.components<2) {
				message='还需要两片分开的区域。试试从一个新的主题出发。';
				return;
			}
			// Intersect exact outgoing link titles locally before asking Wikipedia
			// for IDs. Neither search similarity nor a shared domain is evidence.
			const byTitle = new Map<string,number[]>();
			const origins = [...atlas.nodes].sort((a,b)=>b.last-a.last).slice(0,50);
			for (const n of origins) {
				if (prefs.excluded_domains.includes(n.domain) || prefs.rules['origin:'+n.id] ||
					prefs.rules['page:'+n.id] || prefs.rules['topic:'+n.domain]) continue;
				for (const text of journal.pages.get(n.id)?.links ?? []) {
					const ids=byTitle.get(text) ?? [];
					if (!ids.includes(n.id)) ids.push(n.id);
					byTitle.set(text,ids);
				}
			}
			const shared=[...byTitle].filter(([,ids])=>new Set(ids.map(id=>atlas.byId.get(id)?.component)).size>1)
				.map(([text])=>text).slice(0,15);
			const hits=await resolveTopics(shared,0,signal);
			const candidates=new Map<number,Hit[]>();
			const excluded=blocked(prefs);
			for (const hit of hits) {
				if (hit.ambiguous || excluded.has(hit.pageid)) continue;
				for (const id of byTitle.get(hit.name) ?? []) {
					const options=candidates.get(id) ?? [];
					options.push(hit);
					candidates.set(id,options);
				}
			}
			const pairs=recommendBridges(atlas,candidates);
			const pages=await briefs(pairs.map(p=>p.pageid),signal);
			signal.throwIfAborted();
			results=pairs.filter(p=>{
				const page=pages.find(b=>b.pageid===p.pageid);
				if (!page || page.ambiguous || !page.summary) return false;
				const domain=categoryEvidence(page.categories,labels)?.domain;
				return !domain || !prefs.excluded_domains.includes(domain) && !prefs.rules['topic:'+domain];
			}).slice(0,3);
			if (!results.length) message='在最近词条的可用链接中，还没找到共同指向的未读词条。';
		} catch { if (!signal.aborted) message='暂时无法核对页面链接，请稍后再试。'; }
		finally { busy=false; }
	}
	onDestroy(()=>controller.abort());
</script>

<section aria-label="寻找知识联系">
	<header>
		<h2><Icon name="explore" size={20}/>意想不到的联系</h2>
		<button class="text-link" disabled={busy} onclick={find}>{busy?'核对链接中…':'寻找连接 →'}</button>
	</header>
	{#if !results.length}
		<p role="status">{message || '从最近打开的词条中，找找不同区域共同链接到的未读词条。'}</p>
	{/if}
	{#each results as hit}
		<div>
			<a href={'/article/'+hit.pageid} onclick={e=>trail.link(e,hit.pageid,'daily')}>{hit.title} →</a>
			<p>「{title(hit.origins[0])}」和「{title(hit.origins[1])}」的维基百科页面都链接到它。</p>
		</div>
	{/each}
</section>

<style>
	section { border-top:1px solid var(--border-strong); margin-top:26px; padding:22px 0 8px; }
	header,h2 { display:flex; flex-wrap:wrap; align-items:center; gap:8px; }
	header { justify-content:space-between; margin-bottom:8px; font-size:14px; }
	h2 { font-weight:800; font-size:20px; }
	p { color:var(--secondary); font-size:14px; }
	div { margin-top:12px; padding:12px 16px; background:var(--accent-soft); border-radius:12px; }
	a { color:var(--accent-deep); font-weight:750; }
	a:hover { text-decoration:underline; }
</style>
