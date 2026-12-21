import type { DirectoryProfile, Preferences } from './types';

export type Ratios = Pick<Preferences, 'daily_count' | 'interest_ratio' | 'cross_domain_ratio' | 'random_ratio'>;
export type Kind = 'interest' | 'cross' | 'random';
export interface PickCode {
	pageid: number;
	kind: Kind;
	reason: 'random' | 'peer' | 'link' | 'mention' | 'topic';
	origin?: number;
	topic?: string;
	domain?: string;
}
export interface Candidate extends PickCode {
	title: string;
	summary?: string;
	originTitle?: string;
}
type Scope = {user_id: string; date: string; version: string};
export interface DailyContext extends Scope {
	timezone: string;
	revision: string | null;
	retain_daily: boolean;
	items: PickCode[];
	profile: DirectoryProfile;
	preferences: Ratios;
	enabled: boolean;
}

const kinds: Kind[] = ['interest','cross','random'];
export const dayKey = 'curiosity_daily_v1';

export function quotas(prefs: Ratios) {
	const raw = [prefs.interest_ratio, prefs.cross_domain_ratio, prefs.random_ratio];
	const total = raw.reduce((a,b) => a+b, 0) || 1;
	const exact = raw.map(n => n * prefs.daily_count / total);
	const result = exact.map(Math.floor);
	const remainder = prefs.daily_count - result.reduce((a,b) => a+b, 0);
	const order = [0,1,2].sort((a,b) => (exact[b] - result[b]) - (exact[a] - result[a]));
	for (const i of order.slice(0,remainder)) result[i]++;
	return {interest: result[0], cross: result[1], random: result[2]};
}

export function mix(pool: Candidate[], prefs: Ratios, exclude = new Set<number>()): Candidate[] {
	const unique = new Map<number, Candidate>();
	// Preserve a verified bridge in preference to a weaker match of the same page.
	for (const kind of ['cross', 'interest', 'random']) {
		for (const item of pool) {
			if (item.kind === kind && !exclude.has(item.pageid) && !unique.has(item.pageid))
				unique.set(item.pageid, item);
		}
	}
	const budget = quotas(prefs);
	const queues = kinds.map(kind => [...unique.values()].filter(p => p.kind === kind));
	const picks: Candidate[] = [];
	for (let i = 0; i < prefs.daily_count; i++) {
		for (const [j,kind] of kinds.entries()) {
			if (i < budget[kind] && queues[j].length) picks.push(queues[j].shift()!);
		}
	}
	while (picks.length < prefs.daily_count && queues.some(q => q.length)) {
		for (const q of queues) if (q.length && picks.length < prefs.daily_count) picks.push(q.shift()!);
	}
	return picks;
}

export function replaceOne(items: Candidate[], index: number, pool: Candidate[], exclude = new Set<number>()) {
	if (!items[index]) return items;
	const used = new Set([...exclude, ...items.map(p => p.pageid)]);
	const options = pool.filter(p => !used.has(p.pageid));
	const next = options.find(p => p.kind === items[index].kind) ?? options[0];
	return next ? items.map((p,i) => i === index ? next : p) : items;
}

// A slow or failed source cannot suppress the rest of the issue.
export async function collectPools<T>(sources: (() => Promise<T[]>)[], signal: AbortSignal) {
	signal.throwIfAborted();
	const results = await Promise.allSettled(sources.map(async source => source()));
	signal.throwIfAborted();
	return results.flatMap(r => r.status === 'fulfilled' ? r.value : []);
}

export function codeFor({pageid,kind,reason,origin,topic,domain}: PickCode): PickCode {
	return {pageid,kind,reason,...(origin ? {origin} : {}),...(topic ? {topic} : {}),...(domain ? {domain} : {})};
}

export function memo({user_id,date,version}: Scope, picks: PickCode[]) {
	return JSON.stringify({user_id,date,version,items:picks.map(codeFor)});
}

export function recall(scope: Scope, value: string | null): PickCode[] {
	try {
		const data = JSON.parse(value || '{}');
		if (data.user_id !== scope.user_id || data.date !== scope.date || data.version !== scope.version ||
			!Array.isArray(data.items) || data.items.length > 12) return [];
		if (data.items.some((p: PickCode) => !Number.isSafeInteger(p.pageid) || p.pageid <= 0 ||
			!kinds.includes(p.kind) || !['random','peer','link','mention','topic'].includes(p.reason))) return [];
		return data.items.map(codeFor);
	} catch { return []; }
}

export function blocked(profile: DirectoryProfile) {
	return new Set([
		...profile.origins.filter(o => o.title).map(o => o.pageid),
		...Object.keys(profile.rules).filter(key => profile.rules[key] === 'hide').map(key => Number(key.split(':')[1]))
	]);
}

export function permitted(pick: PickCode, profile: DirectoryProfile) {
	if (pick.domain && profile.excluded_domains.includes(pick.domain)) return false;
	if (pick.origin && !profile.origins.some(o => o.pageid === pick.origin && o.weight > 0)) return false;
	if (pick.topic && !profile.profile.some(d => d.domain === pick.topic && d.topic_weight > 0)) return false;
	return true;
}

export function clearDaily() {
	try { sessionStorage.removeItem(dayKey); } catch { /* Unavailable storage is optional. */ }
}
