import { api } from './api';
import { clearDaily } from './daily';
import { buildAtlas, type Evidence, type Step } from './atlas';
import { trail, type PageRef } from './trail.svelte';
import type { Preferences } from './types';
import { atlasPages, categoryEvidence, pageNames, WikiBusy, type AtlasBatch, type CategoryLabels, type Saved, type Edge } from './wiki';
import { toast } from './toast.svelte';

type PageInfo = {title:string; domain?:string; links:string[]; direct?:Evidence[]; categories?:string[]; titleOnly?:boolean};
type History = {enabled:boolean; version:number; items:Step[]};

export function eventId() {
	if (crypto.randomUUID) return crypto.randomUUID().replaceAll('-','');
	const bytes = crypto.getRandomValues(new Uint8Array(16));
	bytes[6] = (bytes[6] & 15) | 64;
	bytes[8] = (bytes[8] & 63) | 128;
	return Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
}

// Per signed-in reader. Article titles and encyclopedic links stay in memory.
// Only the active breadcrumb is visible when persistent history is off.
class Journal {
	steps = $state.raw<Step[]>([]);
	pages = $state.raw(new Map<number,PageInfo>());
	failed = $state(false);
	partial = $state(false);
	loaded = $state(false);
	checking = $state(false);
	hasMore = $state(false);
	private continuations:AtlasBatch[] = [];
	private unavailable = new Set<number>();
	private scan = 0;
	private epoch = 0;
	private pending = Promise.resolve();
	private revision = 0;

	clear() {
		this.epoch++;
		this.scan++;
		this.checking = this.hasMore = false;
		this.continuations = [];
		this.unavailable.clear();
		this.revision++;
		this.pending = Promise.resolve();
		this.steps = [];
		this.pages = new Map();
		this.loaded = this.failed = this.partial = false;
	}

	view(saved:Saved[], labels:CategoryLabels = {}) {
		const names = new Map<number,string>();
		const ids = new Map<string,number>();
		const domains = new Map<number,string>();
		const links:Evidence[] = [];
		for (const p of saved) {
			if (!p.category) continue;
			const match = categoryEvidence([p.category],labels);
			if (match) domains.set(p.pageid,match.domain);
		}
		for (const [id,p] of this.pages) {
			names.set(id,p.title);
			ids.set(p.title,id);
			if (p.domain) domains.set(id,p.domain);
			if (p.direct) links.push(...p.direct);
		}
		for (const [from,p] of this.pages) {
			for (const title of p.links) {
				const to = ids.get(title);
				if (to && to !== from) links.push({from,to,reason:'维基百科页面链接'});
			}
		}
		return buildAtlas(this.steps,names,saved,links,domains);
	}

	direct(from:number, edges:Edge[]) {
		const p = this.pages.get(from);
		if (!p) return;
		const direct = edges.flatMap(e=>e.pageid ? [{from,to:e.pageid,reason:'Wikidata · '+e.relation}] : []);
		this.pages = new Map(this.pages).set(from,{...p,direct});
	}

	record(ref:PageRef, type:'open'|'read', prefs:Preferences, links:string[]=[], domain?:string, moreLinks=false) {
		const { pageid, qid, source, fromPageid } = ref;
		const event_id = type === 'open' ? ref.eventId! : eventId();
		const event: Step = { pageid, qid, source, event_id, domain,
			parent_id: (type === 'open' ? ref.parentId : ref.eventId) ?? null,
			from_pageid:fromPageid ?? null, event_type:type, timestamp:new Date().toISOString() };
		if (type === 'open') {
			const pages = new Map(this.pages);
			const known = pages.get(pageid);
			pages.set(pageid,{...known,title:ref.title,titleOnly:false,domain:domain ?? known?.domain,
				links:moreLinks && known ? [...new Set([...known.links,...links])] : links});
			this.unavailable.delete(pageid);
			if (!prefs.history_enabled) {
				const active = new Set(trail.steps.map(s=>s.pageid));
				for (const id of pages.keys()) if (!active.has(id)) pages.delete(id);
				this.steps = trail.steps.map((s,i,route)=>({
					pageid:s.pageid, qid:s.qid, source:i ? 'related' : 'direct',
					event_id:s.eventId!,parent_id:route[i-1]?.eventId ?? null,from_pageid:route[i-1]?.pageid ?? null,
					event_type:'open',timestamp:event.timestamp,domain:pages.get(s.pageid)?.domain
				}));
			} else {
				this.steps = [...this.steps,event];
				// The preview has a different set of API modules. Start a separate
				// query for truncated pages instead of reusing its cursor.
				if (moreLinks && !known?.categories && !this.continuations.some(job=>job.ids.includes(pageid))) {
					this.continuations.push({ids:[pageid]});
					this.hasMore=true;
				}
			}
			this.pages = pages;
		}
		if (!prefs.history_enabled) return;
		const epoch = this.epoch;
		const version = prefs.history_version;
		const {timestamp, ...body} = event;
		// Serialize a tab's writes. A child can be opened before its parent POST returns.
		this.pending = this.pending.then(async () => {
			if (epoch !== this.epoch) return;
			try {
				const result = await api.post<{recorded:boolean}>('/api/activity',{...body,version});
				if (!result.recorded) throw new Error();
			} catch {
				if (epoch !== this.epoch) return;
				this.loaded = false;
				toast.show('本次探索未保存，可继续阅读。');
			}
		});
	}

	async refresh(prefs:Preferences, signal:AbortSignal) {
		if (!prefs.history_enabled) return;
		const revision = ++this.revision;
		await this.pending;
		if (signal.aborted || revision !== this.revision) return;
		const previous = this.steps;
		try {
			const data = await api.get<History>('/api/activity/atlas',signal);
			if (signal.aborted || revision !== this.revision) return;
			const changed = !data.enabled || data.version !== prefs.history_version;
			if (changed) {
				this.clear();
				trail.clear();
				clearDaily();
				prefs.history_enabled = data.enabled;
				if (!data.enabled) return;
				prefs.history_version = data.version;
			}
			const ids = new Set(data.items.map(s=>s.event_id));
			const additions = changed ? [] : this.steps.slice(previous.length).filter(s=>!ids.has(s.event_id));
			this.steps = [...data.items,...additions];
			const active = new Set(this.steps.map(s=>s.pageid));
			this.pages = new Map([...this.pages].filter(([id])=>active.has(id)));
			this.continuations = this.continuations.filter(job=>job.ids.every(id=>active.has(id)));
			this.unavailable.clear();
			this.loaded = true;
			this.failed = false;
		} catch {
			if (!signal.aborted && revision === this.revision) this.failed = true;
		}
	}

	async enrich(labels:CategoryLabels,signal:AbortSignal,limit=Infinity) {
		if (signal.aborted) return;
		const scan = ++this.scan;
		const all = [...new Set(this.steps.map(v=>v.pageid).reverse())];
		const queued = new Set(this.continuations.flatMap(job=>job.ids));
		const missing = all.slice(0,limit).filter(id=>(!this.pages.has(id) || this.pages.get(id)?.titleOnly) &&
			!this.unavailable.has(id) && !queued.has(id));
		// Bound automatic work even for a reader with years of history. A request
		// for more metadata starts with as-yet unnamed pages, then unfinished links.
		const tasks:AtlasBatch[] = [];
		for (let i=0;i<missing.length;i+=25) tasks.push({ids:missing.slice(i,i+25)});
		this.partial = this.unavailable.size>0;
		this.checking = true;
		const budget = limit===Infinity ? 12 : 3;
		let job:AtlasBatch|undefined;
		try {
			for (let i=0;i<budget;i++) {
				job = tasks.shift() ?? this.continuations[0];
				if (!job) break;
				const {pages:batch,next} = await atlasPages(job,signal);
				if (signal.aborted || scan!==this.scan) return;
				if (job===this.continuations[0]) this.continuations.shift();
				if (next) this.continuations.push(next);
				const pages = new Map(this.pages);
				for (const p of batch) {
					const prev = pages.get(p.pageid);
					const categories = [...new Set([...(prev?.categories ?? []),...p.categories])];
					pages.set(p.pageid,{...prev,title:p.title,titleOnly:false,categories,
						links:[...new Set([...(prev?.links ?? []),...p.links])],
						domain:categoryEvidence(categories,labels)?.domain ?? prev?.domain});
				}
				if (!next) for (const id of job.ids) {
					if (!pages.has(id)) { this.unavailable.add(id); this.partial=true; }
				}
				this.pages = pages;
			}
		} catch (err) {
			if (signal.aborted || scan!==this.scan) return;
			this.partial = true;
			// A large links response can fail independently of a title lookup.
			// Don't immediately retry when the server asks us to back off.
			const ids=job?.ids.filter(id=>!this.pages.has(id)) ?? [];
			if (ids.length && navigator.onLine && !(err instanceof WikiBusy)) {
				const short=AbortSignal.any([signal,AbortSignal.timeout(4000)]);
				const names=await pageNames(ids,short).catch(()=>new Map<number,string>());
				if (signal.aborted || scan!==this.scan) return;
				const pages=new Map(this.pages);
				for (const [id,title] of names) if (!pages.has(id)) pages.set(id,{title,links:[],titleOnly:true});
				this.pages=pages;
			}
		} finally {
			if (scan===this.scan) {
				this.hasMore = !!(this.continuations.length || tasks.length || all.length>limit);
				this.checking = false;
			}
		}
	}
}

export const journal = new Journal();
