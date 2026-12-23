import type { Step } from './atlas';
import type { DirectoryProfile, Preferences } from './types';
import type { Saved } from './wiki';

export type Library = {
	prefs: Preferences;
	saved: (Saved & {since: number})[];
	visits: Step[];
	rules: DirectoryProfile['rules'];
};

export const backupLimit = 32 * 1024 * 1024;
const format = 'curiosity-device';
const version = 2;

export function makeBackup({saved, visits, prefs, rules}: Library) {
	// Reader IDs, credentials and the current recommendation queue are device-local.
	return {
		format, version, exported_at:new Date().toISOString(), prefs, rules, visits,
		content_sources: {
			summary: '维基百科贡献者 · 导言节选，已转为纯文本。标有 adapted 的离线选读根据来源版本改写。CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/',
			description: 'Wikidata · CC0 https://creativecommons.org/publicdomain/zero/1.0/'
		},
		saved: saved.map(item => ({ ...item, source_url: item.revision
			? 'https://zh.wikipedia.org/w/index.php?oldid=' + item.revision
			: 'https://zh.wikipedia.org/?curid=' + item.pageid }))
	};
}

function check(ok: unknown): asserts ok {
	if (!ok) throw new Error('备份内容不完整或格式有误，未更改本机数据。');
}
function record(value: unknown): Record<string, unknown> {
	check(value && typeof value === 'object' && !Array.isArray(value));
	return value as Record<string, unknown>;
}
function id(v: unknown) {
	check(typeof v === 'number' && Number.isSafeInteger(v) && v > 0);
	return v;
}
function qid(v:unknown) {
	check(v == null || (typeof v === 'string' && /^Q[1-9]\d{0,15}$/.test(v)));
	return v ?? null;
}
function text(v: unknown, max: number) {
	check(typeof v === 'string' && v.length <= max && !v.includes('\0'));
	return v;
}
function time(v: unknown) {
	const date = text(v, 30);
	check(Number.isFinite(Date.parse(date)) && new Date(date).toISOString() === date);
	return date;
}
function bool(v: unknown) {
	check(typeof v === 'boolean');
	return v;
}
function unit(v: unknown) {
	check(typeof v === 'number' && v >= 0 && v <= 1);
	return v;
}
function oneOf<T extends string>(v: unknown, options: readonly T[]) {
	check(typeof v === 'string' && options.some(key => key === v));
	return v as T;
}
function preferences(input: unknown, domains:string[]): Preferences {
	const prefs = record(input);
	const list = (v: unknown) => {
		check(Array.isArray(v) && v.length <= domains.length && new Set(v).size === v.length);
		return v.map(d => oneOf(d,domains));
	};
	const manual_weights:Record<string,number> = {};
	for (const [d,w] of Object.entries(record(prefs.manual_weights))) manual_weights[oneOf(d,domains)] = unit(w);
	const seed_domains = list(prefs.seed_domains);
	const daily_count = id(prefs.daily_count);
	const interest_ratio = unit(prefs.interest_ratio);
	const cross_domain_ratio = unit(prefs.cross_domain_ratio);
	const random_ratio = unit(prefs.random_ratio);
	check(seed_domains.length <= 4 && daily_count >= 3 && daily_count <= 12 && random_ratio >= 0.1 &&
		Math.abs(interest_ratio + cross_domain_ratio + random_ratio - 1) < 1e-6);
	const reminder_time = text(prefs.reminder_time,5);
	check(/^([01]\d|2[0-3]):[0-5]\d$/.test(reminder_time));
	// A portable file can carry history but cannot consent to recording new visits.
	bool(prefs.history_enabled);
	bool(prefs.daily_reminder);
	return {
		daily_count, interest_ratio, cross_domain_ratio, random_ratio, seed_domains, manual_weights,
		excluded_domains:list(prefs.excluded_domains), theme:oneOf(prefs.theme,['auto','light','dark']),
		reminder_time, daily_reminder:false, history_enabled:false, history_version:0,
		weekly_digest:bool(prefs.weekly_digest), retain_daily:bool(prefs.retain_daily),
		updated_at:time(prefs.updated_at)
	};
}

function bookmarks(input: unknown): Library['saved'] {
	check(Array.isArray(input));
	const seen = new Set<number>();
	return input.map(raw => {
		const row = record(raw);
		const pageid = id(row.pageid);
		const title = text(row.title,512);
		const favorite = bool(row.favorite);
		const since = id(row.since);
		check(!seen.has(pageid) && title.trim() && Number.isFinite(new Date(since).getTime()));
		seen.add(pageid);
		return {
			pageid, title, favorite, since, weight:favorite ? 3 : 1,
			...(row.adapted === true ? {adapted:true as const} : {}),
			summary:text(row.summary,1200), description:text(row.description,600),
			category:row.category == null ? null : text(row.category,256),
			qid:qid(row.qid), revision:row.revision == null ? null : id(row.revision)
		};
	});
}

function eventId(v:unknown) {
	check(typeof v === 'string' && /^[a-zA-Z0-9_-]{1,80}$/.test(v));
	return v;
}
function history(input:unknown, domains:string[], legacy:boolean) {
	check(Array.isArray(input));
	const seen = new Set<string>();
	const opened = new Map<string,number>();
	const latest = new Map<number,string>();
	const entries: Step[] = [];
	// Files are newest first. Reconstruct legacy parent IDs from explicit page
	// references only, in insertion order even if the clock has moved backwards.
	for (let i = input.length - 1; i >= 0; i--) {
		const row = record(input[i]);
		const event_id = legacy && !row.event_id ? 'legacy-' + i : eventId(row.event_id);
		const pageid = id(row.pageid);
		const event_type = oneOf(row.event_type,['read','open']);
		const source = oneOf(row.source,['direct','random','search','related','daily','directory','resume','back']);
		const from_pageid = row.from_pageid == null ? null : id(row.from_pageid);
		check(!seen.has(event_id) && from_pageid !== pageid && (source === 'related') === !!from_pageid);
		seen.add(event_id);
		const anchor = event_type === 'read' ? pageid : from_pageid;
		const parent_id = row.parent_id != null ? eventId(row.parent_id) :
			legacy && anchor ? latest.get(anchor) ?? null : null;
		if (parent_id) {
			check((anchor || source === 'back' || source === 'resume') && opened.get(parent_id) === (anchor ?? pageid));
		}
		if (event_type === 'open') {
			opened.set(event_id,pageid);
			latest.set(pageid,event_id);
		}
		entries.push({pageid, qid:qid(row.qid), source, from_pageid, event_type, event_id, parent_id,
			timestamp:time(row.timestamp), domain:row.domain == null ? null : oneOf(row.domain,domains)});
	}
	return entries.reverse();
}

export function decodeBackup(input:unknown, domains:string[]): Library {
	const data = record(input);
	const legacy = data.format === undefined && data.version === undefined;
	if (legacy) check(typeof data.id === 'string' && /^[a-f0-9]{32}$/.test(data.id));
	else {
		if (data.format !== format || data.version !== version) throw new Error('不支持此备份版本。请选择 Curiosity 本机导出的 JSON 文件。');
		time(data.exported_at);
	}
	const rules:Library['rules'] = {};
	for (const [key, action] of Object.entries(record(data.rules))) {
		if (key.startsWith('topic:')) {
			oneOf(key.slice(6),domains);
			rules[key] = oneOf(action,['reduce']);
		} else {
			check(/^(page|origin):[1-9]\d*$/.test(key));
			id(Number(key.split(':')[1]));
			rules[key] = key.startsWith('page:') ? oneOf(action,['hide']) : oneOf(action,['reduce','exclude']);
		}
	}
	return {prefs:preferences(data.prefs,domains), saved:bookmarks(data.saved),
		visits:history(data.visits,domains,legacy), rules};
}
