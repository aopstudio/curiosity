import { blocked, collectPools, permitted, type Candidate, type DailyContext, type PickCode } from './daily';
import { briefs, categoryEvidence, graph, pageNames, peers, preview, random, readingTopics, related, search,
	type CategoryLabels, type Hit, type Brief } from './wiki';
import type { InterestOrigin } from './types';

const timeout = (parent: AbortSignal, ms: number) => AbortSignal.any([parent, AbortSignal.timeout(ms)]);

function interleave<T>(pools: T[][]) {
	const result: T[] = [];
	for (let i = 0; pools.some(p => p.length > i); i++) {
		for (const pool of pools) if (pool.length > i) result.push(pool[i]);
	}
	return result;
}

async function fromOrigin(origin: InterestOrigin, rich: boolean, signal: AbortSignal): Promise<Candidate[]> {
	const id = origin.pageid;
	const convert = (pages: Hit[], reason: Candidate['reason']) => pages.filter(p => p.pageid !== id).map(p => ({
		pageid: p.pageid, title: p.title, kind: 'interest' as const, origin: id, originTitle: origin.title, reason
	}));
	const links = related(id, signal).then(result => convert(result, 'link')).catch(() => []);
	if (!rich) return links;
	try {
		const view = await preview(id, signal);
		const qid = view.entry.qid;
		const direct = qid ? graph(qid, signal) : Promise.resolve([]);
		const [similar, mentions] = await Promise.all([
			peers(qid ?? '', direct, signal, {pageid:id, categories:view.categories.slice(0,2), links:view.links,entry:view.entry})
				.then(hits => convert(hits, 'peer')).catch(() => []),
			readingTopics(view.entry.summary, view.links, view.entry, signal)
				.then(hits => convert(hits.filter(t => !t.ambiguous), 'mention')).catch(() => [])
		]);
		return interleave([similar, mentions, await links]).map(c => ({...c,originTitle:view.entry.title}));
	} catch { return links; }
}

export async function candidatePool(ctx: DailyContext, labels: CategoryLabels, signal: AbortSignal, omit = new Set<number>()) {
	const { profile } = ctx;
	const excluded = blocked(profile);
	for (const id of omit) excluded.add(id);
	const origins = profile.origins.filter(o => o.weight > 0).slice(0,2);
	const topics = profile.profile.filter(d => d.topic_weight > 0).sort((a,b) => b.topic_weight - a.topic_weight)
		.slice(0, origins.length ? 1 : 2);
	const randomPool = async (): Promise<Candidate[]> =>
		(await random(timeout(signal, 5000), 20)).map(p=>({...p,kind:'random',reason:'random'}));
	const collected = await collectPools<Candidate[]>([
		async () => [await randomPool()],
		...topics.map(d => async () => [(await search(d.name,timeout(signal,6500)))
			.map((p): Candidate => ({pageid:p.pageid,title:p.title,topic:d.domain,kind:'interest',reason:'topic'}))]),
		...origins.map((o,i) => async () => [await fromOrigin(o, i === 0, timeout(signal,8500))])
	],signal);
	signal.throwIfAborted();
	const ordered = interleave(collected).filter(p=>!excluded.has(p.pageid) && p.pageid>0);
	const ids = [...new Set(ordered.map(p=>p.pageid))].slice(0,40);
	const details = new Map<number,Brief>();
	const unchecked = new Set<number>();
	for (let i=0;i<ids.length;i+=20) {
		const batch = ids.slice(i,i+20);
		try {
			for (const page of await briefs(batch, timeout(signal,4200))) details.set(page.pageid,page);
		} catch {
			signal.throwIfAborted();
			for (const id of batch) unchecked.add(id);
		}
	}
	const candidates = ordered.flatMap(item => {
		const page = details.get(item.pageid);
		if (!page) return unchecked.has(item.pageid) ? [item] : [];
		if (page.ambiguous || !page.summary) return [];
		const domain = categoryEvidence(page.categories,labels)?.domain;
		const start = item.topic || origins.find(o=>o.pageid===item.origin)?.domain;
		const kind = start && domain && domain !== start ? 'cross' : item.kind;
		const pick: Candidate = {...item, kind, domain, title: page.title, summary: page.summary};
		return permitted(pick, profile) ? [pick] : [];
	});
	signal.throwIfAborted();
	return candidates;
}

export async function hydrate(picks: PickCode[], ctx: DailyContext, signal: AbortSignal) {
	const titles = new Map(ctx.profile.origins.map(o => [o.pageid,o.title]));
	const pages = await briefs(picks.map(i=>i.pageid), signal);
	const missing = picks.flatMap(p => p.origin && !titles.get(p.origin) ? [p.origin] : []);
	if (missing.length) {
		const names = await pageNames(missing,signal).catch(()=>new Map<number,string>());
		for (const [id,name] of names) titles.set(id,name);
	}
	signal.throwIfAborted();
	return picks.flatMap(p => {
		const page = pages.find(b=>b.pageid===p.pageid);
		if (!page || page.ambiguous) return [];
		return [{...p,title:page.title,summary:page.summary,originTitle:p.origin ? titles.get(p.origin) : undefined}];
	});
}
