export interface Entry {
	pageid: number;
	title: string;
	summary: string;
	description: string;
	qid: string | null;
	revision: number | null;
	favorite: boolean;
	adapted?: true;
}
export type Saved = Entry & { weight: number; category?: string | null };
export type Hit = { pageid: number; title: string; snippet?: string; reason?: string; description?: string };
type ImageInfo = { thumburl?: string; descriptionurl?: string; extmetadata?: Labels };
type Page = Hit & { ns?: number; pageimage?: string; imageinfo?: ImageInfo[]; categories?: { title: string }[]; redirect?: boolean; extract?: string; lastrevid?: number; pageprops?: { wikibase_item?: string }; links?: Hit[] };
type Labels = Record<string, { value: string }>;
type Claim = { rank: string; mainsnak: { datavalue?: { value: { id?: string } } } };
type Result = {
	continue?: Record<string,string>;
	error?: { code: string };
	query?: { redirects?: {from: string; to: string}[]; normalized?: {from: string; to: string}[]; converted?: {from: string; to: string}[]; search?: Hit[]; random?: { id: number; title: string }[]; pages?: Page[] };
	entities?: Record<string, { sitelinks?: { zhwiki?: { title: string } }; descriptions?: Labels; labels?: Labels; claims?: Record<string, Claim[]> }>;
};

// Keep each Wikimedia endpoint serial. Aborted queued work never reaches fetch.
const queues = new Map<string, Promise<void>>();
export class WikiBusy extends Error {}

async function request(params: Record<string, string>, signal: AbortSignal, data: boolean | 'commons' = false): Promise<Result> {
	const url = new URL(data === 'commons' ? 'https://commons.wikimedia.org/w/api.php' : data ? 'https://www.wikidata.org/w/api.php' : 'https://zh.wikipedia.org/w/api.php');
	url.search = new URLSearchParams({ action: 'query', format: 'json', formatversion: '2', origin: '*', ...params }).toString();
	const prior = queues.get(url.origin);
	let release!: () => void;
	const slot = new Promise<void>(resolve => { release = resolve; });
	queues.set(url.origin, slot);
	try {
		if (prior) await prior;
		signal.throwIfAborted();
		const response = await fetch(url, { credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store',
			signal: AbortSignal.any([signal, AbortSignal.timeout(12000)]) });
		if (!response.ok) {
			const message='维基服务暂时不可用（' + response.status + '）';
			if ([403,429,503].includes(response.status) || response.headers.has('Retry-After')) throw new WikiBusy(message);
			throw new Error(message);
		}
		const result: Result = await response.json();
		if (result.error && ['ratelimited','maxlag'].includes(result.error.code)) throw new WikiBusy('维基服务繁忙，请稍后再试');
		if (result.error || !(params.action === 'wbgetentities' ? result.entities : result.query)) throw new Error('维基服务没有返回有效数据');
		return result;
	} finally {
		if (queues.get(url.origin) === slot) queues.delete(url.origin);
		release();
	}
}

export async function search(q: string, signal: AbortSignal) {
	const result = await request({ list: 'search', srsearch: q, srnamespace: '0', srlimit: '12' }, signal);
	return (result.query?.search ?? []).map(hit => ({
		...hit, snippet: hit.snippet?.replace(/<[^>]*>/g, '').replaceAll('&quot;', '"').replaceAll('&amp;', '&')
	}));
}

export async function random(signal: AbortSignal, count = 6) {
	return (await request({ list: 'random', rnnamespace: '0', rnfilterredir: 'nonredirects',
		rnlimit: String(count) }, signal)).query?.random?.map(hit => ({
			pageid: hit.id, title: hit.title
		})) ?? [];
}

export async function preview(id: number, signal: AbortSignal) {
	const result = await request({ pageids: String(id), prop: 'extracts|pageprops|links|info|categories|pageimages',
		piprop: 'name', pilicense: 'free', clshow: '!hidden', cllimit: '50',
		exintro: '1', explaintext: '1', exchars: '600', plnamespace: '0', pllimit: '500' }, signal);
	const page = result.query?.pages?.[0];
	if (!page || page.pageid !== id) throw new Error('找不到这个词条，请重新搜索。');
	const qid = page.pageprops?.wikibase_item ?? null;
	const entry: Entry = { pageid: id, title: page.title, qid, description: "", favorite: false,
		summary: Array.from(page.extract?.trim() ?? '').slice(0, 600).join(''), revision: page.lastrevid ?? null };
	return { entry, imageName: page.pageimage, redirect: !!page.redirect, ambiguous: !!page.pageprops && 'disambiguation' in page.pageprops,
		moreLinks: !!(result.continue?.plcontinue || result.continue?.clcontinue),
		categories: (page.categories ?? []).map(c => c.title), links: (page.links ?? []).map(link => link.title).filter(t => t !== entry.title) };
}

export async function describe(qid: string, signal: AbortSignal) {
	let description = '';
	try {
		const entity = (await request({ action: 'wbgetentities', ids: qid, props: 'descriptions',
			languages: 'zh-hans|zh|en' }, signal, true)).entities?.[qid];
		const d = entity?.descriptions;
		description = (d?.['zh-hans']?.value ?? d?.zh?.value ?? d?.en?.value ?? '').slice(0, 300);
	} catch { signal.throwIfAborted(); }
	return description;
}

export async function related(id: number, signal: AbortSignal) {
	const result = await request({ generator: 'links', pageids: String(id), gplnamespace: '0',
		gpllimit: '50', prop: 'info' }, signal);
	return (result.query?.pages ?? []).filter(p => p.pageid > 0 && p.pageid !== id);
}

export function choose<T>(items: T[], weight: (item: T) => number): T | undefined {
	let n = Math.random() * items.reduce((sum, item) => sum + weight(item), 0);
	return items.find(item => (n -= weight(item)) < 0);
}

export type Edge = { id: string; pageid?: number; relation: string; title: string; group?: string };
export function directEdges(edges: Edge[]) {
	return edges.filter(edge => !edge.group && edge.pageid && edge.id !== 'Q5').slice(0, 6);
}

export async function graph(qid: string, signal: AbortSignal): Promise<Edge[]> {
	const properties = {
		P800: '代表作或成果', P50: '作者', P170: '创作者', P57: '导演', P86: '作曲者',
		P144: '基于', P61: '发现者或发明者', P178: '开发者', P737: '受其影响', P184: '博士导师',
		P185: '指导的博士生', P166: '所获奖项', P101: '研究领域', P361: '所属整体',
		P527: '组成部分', P136: '体裁', P400: '运行平台', P2579: '研究该主题的学科',
		P31: '属于', P279: '上位概念', P106: '职业'
	};
	const result = await request({ action: 'wbgetentities', ids: qid, props: 'claims' }, signal, true);
	const claims = result.entities?.[qid]?.claims;
	const edges = new Map<string, string>();
	for (const [key, relation] of Object.entries(properties)) {
		let remaining = key === 'P800' || key === 'P101' ? 3 : 1;
		const candidates = [...(claims?.[key] ?? [])].sort((a, b) =>
			Number(b.rank === 'preferred') - Number(a.rank === 'preferred'));
		for (const claim of candidates) {
			const id = claim.mainsnak.datavalue?.value?.id;
			if (id && id !== qid && claim.rank !== 'deprecated' && /^Q\d+$/.test(id) && !edges.has(id)) {
				edges.set(id, relation);
				if (--remaining === 0) break;
			}
		}
	}
	if (!edges.size) return [];
	const labels = await request({ action: 'wbgetentities', ids: [...edges.keys()].join('|'),
		props: 'labels|sitelinks', sitefilter: 'zhwiki', languages: 'zh-hans|zh|en' }, signal, true);
	const titles = [...edges.keys()].flatMap(id => labels.entities?.[id]?.sitelinks?.zhwiki?.title ?? []);
	let pages: Page[] = [];
	if (titles.length) {
		try {
			pages = (await request({ titles: titles.join('|'), prop: 'pageprops|info',
				ppprop: 'wikibase_item|disambiguation' }, signal)).query?.pages ?? [];
		} catch { signal.throwIfAborted(); } // Labels are still useful as explicit searches.
	}
	return [...edges].map(([id, relation]) => {
		const l = labels.entities?.[id]?.labels;
		const key = relation === '上位概念' ? 'P279' : relation === '属于' ? 'P31' : relation === '职业' ? 'P106' : undefined;
		const site = labels.entities?.[id]?.sitelinks?.zhwiki?.title;
		const page = site && pages.find(p => p.title === site && p.pageprops?.wikibase_item === id &&
			!p.redirect && !('disambiguation' in p.pageprops) && !p.ns && p.pageid > 0);
		return { id, pageid: page ? page.pageid : undefined, relation, group: key, title: l?.['zh-hans']?.value ?? l?.zh?.value ?? site ?? l?.en?.value ?? id };
	});
}

export type Peer = Hit & { reason: string; matchCount?: number; corroborated?: boolean };

// Use the same property in both directions. An instance and a subclass
// of the same item are at different levels and must not be mixed.
async function wikidataPeers(qid: string, edges: Edge[], signal: AbortSignal): Promise<Peer[]> {
	const skip = new Set(['Q5', 'Q35120', 'Q488383', 'Q4167410', 'Q13406463', 'Q151885']);
	const groups = edges.filter(e => e.group && !skip.has(e.id))
		.sort((a, b) => Number(b.group === 'P279') - Number(a.group === 'P279')).slice(0, 2);
	if (!groups.length) return [];
	const results = await Promise.allSettled(groups.map(async group => {
		const response = await request({ list: 'search', srnamespace: '0', srprop: '', srlimit: '25',
			srsearch: 'haswbstatement:' + group.group + '=' + group.id
		}, signal, true);
		return (response.query?.search ?? []).map(hit => hit.title);
	}));
	signal.throwIfAborted();
	if (results.every(r => r.status === 'rejected')) throw new Error('查询同类失败');
	const excluded = new Set([qid, ...edges.map(e => e.id)]);
	const matches = new Map<string, Edge[]>();
	results.forEach((result, i) => {
		if (result.status !== 'fulfilled') return;
		for (const id of result.value) {
			if (!/^Q\d+$/.test(id) || excluded.has(id)) continue;
			matches.set(id, [...(matches.get(id) ?? []), groups[i]]);
		}
	});
	if (!matches.size) return [];
	const data = await request({ action: 'wbgetentities', ids: [...matches.keys()].join('|'),
		props: 'sitelinks', sitefilter: 'zhwiki' }, signal, true);
	const candidates = [...matches].flatMap(([id, shared]) => {
		const title = data.entities?.[id]?.sitelinks?.zhwiki?.title;
		return title ? [{ id, title, shared }] : [];
	}).sort((a, b) => b.shared.length - a.shared.length);
	if (!candidates.length) return [];
	const pages = await request({ titles: candidates.map(c => c.title).join('|'), prop: 'pageprops|description',
		ppprop: 'wikibase_item|disambiguation' }, signal);
	const items: Peer[] = [];
	for (const candidate of candidates) {
		const page = pages.query?.pages?.find(p => p.pageprops?.wikibase_item === candidate.id);
		if (!page || !page.pageid || (page.pageprops && 'disambiguation' in page.pageprops)) continue;
		const reason = candidate.shared.map(e => (e.group === 'P279' ? '共同上位概念' :
			e.group === 'P106' ? '相同职业' : '同属') + ' · ' + e.title).join(' / ');
		items.push({ pageid: page.pageid, title: page.title, reason, description:page.description, matchCount: candidate.shared.length });
	}
	return items;
}

export async function excerpt(pageid: number, signal: AbortSignal) {
	const result = await request({ pageids: String(pageid), prop: 'extracts', explaintext: '1', exchars: '1200' }, signal);
	return (result.query?.pages?.[0]?.extract ?? '').slice(0, 1300);
}

// Generate candidates only in academic contexts. A title must resolve on zh Wikipedia.
function disciplines(text: string) {
	const terms = new Set<string>();
	for (const part of text.split(/[。！？\n]/)) {
		if (!/著作|研究|專攻|专攻|学科|學科|领域|領域|学家|學家|專長|专长|《/.test(part)) continue;
		for (const m of part.matchAll(/(?:^|[，、：与和及《])([数數哲医醫法史文美神][学學])(?=[，、。》]|$)/gu)) terms.add(m[1]);
		for (const match of part.matchAll(/([\p{Script=Han}]{2,7})[学學](?!校|院|生|位|界|期|習|习|系|士)/gu)) {
			const stem = match[1].split(/包括|研究|专攻|專攻|主攻|以及|从事|從事|擅长|擅長|主要|其中|和|与|與|及|的/).pop()!;
			if (/大$|中小$|小$|留$|中$/.test(stem)) continue;
			for (const candidate of [stem, stem.replace(/^(中国|中國|古代|古籍|古|现代|現代)/, '')]) {
				if (candidate.length >= 2) terms.add(candidate + match[0].slice(-1));
			}
		}
	}
	return [...terms];
}

// Combine distinct evidence types so one long list cannot crowd out the others.
export function readingCandidates(text: string, links: string[], title: string, normalize=(s:string)=>s) {
	const candidates = new Map<string, string>();
	const sourceName = normalize(title);
	const add = (name: string, reason: string) => {
		if (name.length >= 2 && name.length <= 50 && !candidates.has(name) && normalize(name)!==sourceName)
			candidates.set(name, reason);
	};
	const works = [...text.matchAll(/《([^《》|\n]{2,40})》/gu)].map(m => m[1]);
	const fields = disciplines(text);
	// Content can be in the device's preferred variant while page links retain
	// their canonical spellings. Match folded text, but resolve the original title.
	const body = normalize(text);
	const mentions = links.flatMap(name=>{
		const folded = normalize(name);
		const at = body.indexOf(folded);
		return at>=0 && folded.length>=2 && folded!==sourceName ? [{name,folded,at}] : [];
	}).sort((a,b)=>a.at-b.at || b.folded.length-a.folded.length)
		.filter(({folded},i,all)=>!all.some((other,j)=>other.folded===folded ? j<i : other.folded.includes(folded)))
		.map(item=>item.name);
	for (let i = 0; i < Math.max(fields.length, works.length, mentions.length); i++) {
		if (fields[i]) add(fields[i], '从文中提取的学科');
		if (works[i]) add(works[i], '文中提及的作品');
		if (mentions[i]) add(mentions[i], '正文提及并链接');
	}
	return candidates;
}

export type Topic = Hit & { name: string; ambiguous: boolean; summary?:string; explicit?:boolean };

// The dictionary is loaded only for article relationships. A missing optional
// chunk must not prevent opening the verified links in their original order.
async function rerank<T extends Topic | Peer>(entry:Entry, items:T[], links:string[], categories?:string[]) {
	if (items.length < 2 || !entry.summary) return items;
	const module = await import('./relevance.ts').catch(()=>null);
	return module ? module.rankRelated({...entry,links,categories},items) : items;
}

export async function readingTopics(text: string, links: string[], entry: Entry, signal: AbortSignal) {
	const module = await import('./relevance.ts').catch(()=>null);
	signal.throwIfAborted();
	let candidates;
	try {
		candidates = readingCandidates(text,links,entry.title,module?.canonical);
	} catch {
		candidates = readingCandidates(text,links,entry.title);
	}
	const matches = await resolveTopics([...candidates.keys()], entry.pageid, signal, true);
	const baseline = matches.map(item=>{
		const reason = candidates.get(item.name);
		return {...item,reason,explicit:reason!=='正文提及并链接'};
	}).sort((a,b)=>Number(b.explicit)-Number(a.explicit));
	return module ? module.rankRelated({...entry,links},baseline) : baseline;
}

export async function resolveTopics(names: string[], current: number, signal: AbortSignal, withText=false) {
	const found = new Map<number, Topic>();
	// Bound individual request URLs without truncating the candidate list.
	for (let offset = 0; offset < names.length; offset += 15) {
		signal.throwIfAborted();
		const batch = names.slice(offset, offset + 15);
		const matches = await resolveBatch(batch, current, signal, withText);
		for (const item of matches) {
			if (!found.has(item.pageid)) found.set(item.pageid, item);
		}
	}
	return [...found.values()];
}

async function resolveBatch(names: string[], current: number, signal: AbortSignal, withText:boolean) {
	const { query } = await request({ titles: names.join('|'), redirects: '1', converttitles: '1',
		prop: withText ? 'pageprops|description|extracts' : 'pageprops',
		...(withText ? {exintro:'1',explaintext:'1',exlimit:'15',exchars:'170'} : {}),
		ppprop: 'disambiguation' }, signal);
	const aliases = new Map([...(query?.normalized ?? []), ...(query?.converted ?? []), ...(query?.redirects ?? [])].map(r => [r.from, r.to]));
	const found = new Map<number, Topic>();
	for (const name of names) {
		let title = name;
		for (let i = 0; i < 5 && aliases.has(title); i++) title = aliases.get(title)!;
		const page = query?.pages?.find(p => p.title === title);
		if (!page?.pageid || page.pageid === current || found.has(page.pageid)) continue;
		found.set(page.pageid, { name, title, pageid: page.pageid,
			...(withText ? {description:page.description,summary:page.extract?.slice(0,180)} : {}),
			ambiguous: !!page.pageprops && 'disambiguation' in page.pageprops });
	}
	return [...found.values()];
}

type PeerContext = { pageid: number; categories: string[]; links: string[]; entry?: Entry };
type CategoryGroup = { label: string; pages: Page[] };

// Maintenance and date categories alone are weak evidence of a shared subject.
function usableCategory(label: string) {
	return !/出生|逝世|消歧義|消歧义|維基|维基|頁面|页面|小作品|條目|条目|列表|模板|\d+年|世紀|世纪|年代/.test(label);
}

export function rankCategories(context: PeerContext, groups: CategoryGroup[], wd: Peer[]): Peer[] {
	const links = new Set(context.links);
	const matches = new Map<number, {
		page: Hit; labels: Set<string>; reasons: Set<string>; wdCount: number; position: number;
	}>();
	function record(page: Hit, position: number) {
		const item = matches.get(page.pageid) ?? {
			page, labels: new Set<string>(), reasons: new Set<string>(), wdCount: 0, position
		};
		item.position = Math.min(position, item.position);
		matches.set(page.pageid, item);
		return item;
	}
	for (const { label, pages } of groups) {
		if (!usableCategory(label)) continue;
		for (const [index, page] of pages.entries()) {
			if (!page.pageid || page.pageid === context.pageid || page.redirect ||
				(page.pageprops && 'disambiguation' in page.pageprops)) continue;
			record(page, index).labels.add(label);
		}
	}
	for (const [index, peer] of wd.entries()) {
		if (!peer.pageid || peer.pageid === context.pageid) continue;
		const item = record(peer, index);
		item.reasons.add(peer.reason);
		item.wdCount = Math.max(item.wdCount, peer.matchCount ?? 1);
	}
	// Each source gets one vote. Interleave tied results by their original position.
	const ranked = [...matches.values()].map(({ page, labels, reasons, wdCount, position }) => {
		const votes = Number(labels.size > 0) + Number(reasons.size > 0);
		const evidence = [...reasons];
		if (labels.size) evidence.unshift('共同分类 · ' + [...labels].join('、'));
		const peer = { pageid: page.pageid, title: page.title, reason: evidence.join(' / '),
			...(page.description ? {description:page.description} : {}), ...(votes>1 ? {corroborated:true} : {}) };
		return { peer, votes, support: labels.size + wdCount, linked: Number(links.has(page.title)), position };
	});
	return ranked.sort((a,b) => b.votes - a.votes || b.linked - a.linked || b.support - a.support ||
		a.position - b.position || a.peer.pageid - b.peer.pageid).map(item => item.peer);
}

async function categoryPeers(context: PeerContext, signal: AbortSignal) {
	const labels = context.categories.map(t => t.replace(/^[^:]+:/, ''))
		.filter(usableCategory).slice(0, 5);
	const groups: CategoryGroup[] = [];
	for (let i = 0; i < labels.length; i += 2) {
		signal.throwIfAborted();
		const results = await Promise.allSettled(labels.slice(i, i + 2).map(async label => {
			const response = await request({ generator: 'categorymembers', gcmtitle: 'Category:' + label,
				gcmnamespace: '0', gcmtype: 'page', gcmlimit: '50', prop: 'pageprops|info|description',
				ppprop: 'disambiguation' }, signal);
			return { label, pages: response.query?.pages ?? [] };
		}));
		for (const result of results) if (result.status === 'fulfilled') groups.push(result.value);
	}
	signal.throwIfAborted();
	if (labels.length && !groups.length) throw new Error('分类查询不可用');
	return groups;
}

export async function peers(qid: string, edges: Promise<Edge[]>, signal: AbortSignal, context: PeerContext): Promise<Peer[]> {
	const [wiki, data] = await Promise.allSettled([
		categoryPeers(context, signal),
		edges.then(items => wikidataPeers(qid, items, signal))
	]);
	signal.throwIfAborted();
	const groups = wiki.status === 'fulfilled' ? wiki.value : [];
	const wd = data.status === 'fulfilled' ? data.value : [];
	if (!groups.length && !wd.length && (wiki.status === 'rejected' || data.status === 'rejected'))
		throw new Error('同类查询不可用');
	const baseline = rankCategories(context, groups, wd);
	return context.entry ? rerank(context.entry,baseline,context.links,context.categories) : baseline;
}

export type Illustration = { url: string; source: string; license: string; licenseUrl: string; author: string; title: string };

export function licensedImage(info?: ImageInfo): Illustration | null {
	const meta = info?.extmetadata;
	const url = info?.thumburl;
	const source = info?.descriptionurl;
	const license = meta?.LicenseShortName?.value;
	const licenseUrl = meta?.LicenseUrl?.value;
	// Never insert the HTML from Commons into the document.
	const plain = (value?: string) => value?.replace(/<[^>]*>/g, ' ').replace(/&amp;/g, '&')
		.replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&nbsp;/g, ' ').replace(/\s+/g, ' ').trim() ?? '';
	const title = plain(meta?.ObjectName?.value);
	const artist = plain(meta?.Artist?.value);
	const credit = plain(meta?.Credit?.value);
	const custom = plain(meta?.Attribution?.value);
	// CommonsMetadata specifies that custom attribution replaces Artist + Credit.
	if (String(meta?.Restrictions?.value ?? '').trim() || (meta?.Attribution?.value && !custom)) return null;
	if (!custom && (!artist || /^(unknown|未知|不详)$/i.test(artist))) return null;
	const author = custom || [artist, credit !== artist ? credit : ''].filter(Boolean).join(' · ');
	if (!url?.startsWith('https://upload.wikimedia.org/wikipedia/commons/') ||
		!source?.startsWith('https://commons.wikimedia.org/wiki/File:') ||
		!license || !licenseUrl || !author || title.length > 300 || author.length > 500 || /^(unknown|未知|不详)$/i.test(author)) return null;
	const match = /^CC (BY(?:-SA)?) ([234]\.0|2\.5)$/.exec(license);
	if (!match || licenseUrl !== 'https://creativecommons.org/licenses/' + match[1].toLowerCase() + '/' + match[2] + '/') return null;
	return { url, source, license, licenseUrl, author, title };
}

export async function illustration(name: string, signal: AbortSignal) {
	if (!name || /[|#]/.test(name)) return null;
	const data = await request({ titles: 'File:' + name, prop: 'imageinfo', iiprop: 'url|extmetadata',
		iiurlwidth: '640', iiextmetadatafilter: 'Artist|ObjectName|Credit|Attribution|Restrictions|LicenseShortName|LicenseUrl' }, signal, 'commons');
	return licensedImage(data.query?.pages?.[0]?.imageinfo?.[0]);
}

export type CategoryLabels = Record<string, string[]>;

export function categoryEvidence(categories: string[], labels: CategoryLabels = {}) {
	const present = new Set(categories.map(t => t.replace(/^[^:]+:/, '')));
	const matches = Object.entries(labels).flatMap(([domain, names]) => {
		const category = names.find(name => present.has(name));
		return category ? [{domain, category}] : [];
	});
	return matches.length === 1 ? matches[0] : undefined;
}

export async function pageNames(ids: number[], signal: AbortSignal) {
	const names = new Map<number, string>();
	const unique = [...new Set(ids)];
	for (let offset = 0; offset < unique.length; offset += 50) {
		const result = await request({pageids: unique.slice(offset, offset + 50).join('|'), prop: 'info'}, signal);
		for (const page of result.query?.pages ?? []) {
			if (page.pageid && page.title && !page.redirect) names.set(page.pageid, page.title);
		}
	}
	return names;
}

export type Brief = Hit & { summary: string; categories: string[]; qid: string | null; ambiguous: boolean };

// Multiple extracts require exintro. Bound both URL size and response size.
export async function briefs(ids: number[], signal: AbortSignal): Promise<Brief[]> {
	if (ids.length > 20) throw new RangeError('一次最多查询 20 篇');
	if (!ids.length) return [];
	const result = await request({ pageids: ids.join('|'), prop: 'info|pageprops|extracts|categories',
		clshow: '!hidden', cllimit: '500', ppprop: 'wikibase_item|disambiguation',
		exintro: '1', exlimit: String(ids.length), explaintext: '1', exchars: '240' }, signal);
	return (result.query?.pages ?? []).filter(page => page.pageid > 0 && !page.ns && !page.redirect)
		.map(page => ({
			pageid: page.pageid, title: page.title, summary: Array.from(page.extract?.trim() ?? '').slice(0,240).join(''),
			categories: (page.categories ?? []).map(c => c.title), qid: page.pageprops?.wikibase_item ?? null,
			ambiguous: !!page.pageprops && 'disambiguation' in page.pageprops
		}));
}

// Links and categories have separate cursors. Keep the original batch intact
// and forward only the continuation fields associated with these two modules.
export type AtlasBatch = {ids:number[]; cursor?:Record<string,string>};
export async function atlasPages({ids,cursor}:AtlasBatch, signal: AbortSignal) {
	const result = await request({pageids:ids.join('|'),prop:'info|categories|links',
		clshow:'!hidden',cllimit:'500',plnamespace:'0',pllimit:'500',...cursor},signal);
	const pages = (result.query?.pages ?? []).filter(page=>ids.includes(page.pageid) && !page.ns && !page.redirect && page.title)
		.map(page=>({pageid:page.pageid,title:page.title,
			categories:(page.categories ?? []).map(c=>c.title),
			links:(page.links ?? []).map(l=>l.title)}));
	const next=Object.fromEntries(Object.entries(result.continue ?? {}).filter(([key,value])=>
		['continue','plcontinue','clcontinue'].includes(key) && typeof value==='string'));
	return {pages,next:next.plcontinue || next.clcontinue ? {ids,cursor:next} : undefined};
}
