// One device, one private reader. Read/modify/write in a single IndexedDB transaction.
import { ApiError } from './api';
import { domains, labels } from './domains';
import type { Preferences, Visit, DirectoryProfile, InterestOrigin } from './types';
import type { Saved } from './wiki';
import type { PickCode } from './daily';

interface Reader {
	id: string;
	prefs: Preferences;
	saved: (Saved & {since: number})[];
	visits: Visit[];
	rules: DirectoryProfile['rules'];
	batch?: { date:string; revision:string; items:PickCode[] };
}
function newId() {
	return Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2,'0')).join('');
}
const day = 86400000;
function dateKey(d: Date) {
	return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,10);
}
function fresh(): Reader {
	return {
		id: newId(), saved: [], visits: [], rules: {},
		prefs: {
			history_enabled:false, history_version:0, retain_daily:false, daily_count:10,
			interest_ratio:0.5, cross_domain_ratio:0.3, random_ratio:0.2, theme:'auto',
			seed_domains:[], excluded_domains:[], manual_weights:{}, daily_reminder:false,
			reminder_time:'09:00', weekly_digest:true, updated_at:new Date().toISOString()
		}
	};
}
function domain(category?: string|null) {
	return category && Object.keys(labels).find(key=>labels[key].includes(category)) || null;
}
function interest({saved, visits, prefs, rules}: Reader): DirectoryProfile {
	const {manual_weights, excluded_domains, seed_domains} = prefs;
	const sources = new Map<number, InterestOrigin>();
	const decay = (time:number) => 2 ** (-Math.max(0,Date.now()-time)/(30*day));
	for (const p of saved) sources.set(p.pageid,{
		pageid:p.pageid, title:p.title, qid:p.qid, category:p.category ?? null, domain:domain(p.category),
		base:p.weight*decay(p.since), weight:0, signal:p.favorite?'favorite':'saved', excluded:false,reduced:false
	});
	if (prefs.history_enabled) for (const v of visits) {
		const base = v.event_type==='read' ? (v.source==='search'?0.8:v.source==='related'?0.65:v.source==='daily'?0.35:0.45)
			: v.source==='search'?0.25:v.source==='related'?0.4:0;
		const strength = base * decay(Date.parse(v.timestamp));
		if (!sources.get(v.pageid)?.title && strength > (sources.get(v.pageid)?.base ?? 0)) sources.set(v.pageid,{
			pageid:v.pageid,qid:v.qid,category:null,domain:null,signal:v.event_type,source:v.source,
			base:strength,weight:0,excluded:false,reduced:false
		});
	}
	const origins = [...sources.values()];
	for (const o of origins) {
		const rule = rules['origin:'+o.pageid];
		o.excluded = rule==='exclude';
		o.reduced = rule==='reduce';
		const key = o.domain ?? '';
		if (!o.excluded && !excluded_domains.includes(key) && rules['page:'+o.pageid]!=='hide')
			o.weight = o.base * (o.reduced?0.25:1) * 2*(manual_weights[key]??0.5);
	}
	origins.sort((a,b)=>b.weight-a.weight);
	const sum = (key:string|null)=>origins.filter(o=>o.domain===key).reduce((n,o)=>n+o.weight,0);
	const profile = domains.map(({id,name,name_en,color})=>{
		const manual = manual_weights[id]??0.5;
		const excluded = excluded_domains.includes(id);
		const is_seed = seed_domains.includes(id);
		const topic_weight = excluded?0:((is_seed?2*manual:0)+Math.max(0,2*manual-1))*(rules['topic:'+id]?0.25:1);
		return {domain:id,name,name_en,color,manual,excluded,is_seed,topic_weight,weight:sum(id)+topic_weight,
			share:0,event_count:origins.filter(o=>o.domain===id).length};
	});
	const total = profile.reduce((n,p)=>n+p.weight,sum(null));
	for (const p of profile) p.share = p.weight/(total||1);
	return {profile,origins,rules,manual_weights,excluded_domains,seed_domains,cold_start:!total,unclassified_share:sum(null)/(total||1)};
}

function report(s:Reader, now:Date, timezone:string) {
	if (!s.prefs.history_enabled) return {enabled:false};
	const monday = new Date(now);
	monday.setDate(now.getDate()-(now.getDay()+6)%7);
	const start = dateKey(monday);
	const days = Array.from({length:7},()=>new Set<number>());
	const week = new Set<number>();
	const counts:Record<string,number> = {};
	const tags = new Map(s.saved.map(p=>[p.pageid,domain(p.category)]));
	const edges = new Map<string,{pageid:number;from_pageid:number;count:number}>();
	const recent = s.visits.filter(v=>v.event_type==='open');
	const evidence = new Map<number,string>();
	for (const {pageid,from_pageid,timestamp,domain} of recent) {
		if (from_pageid && from_pageid!==pageid) {
			const key = from_pageid+'-'+pageid;
			edges.set(key,{from_pageid,pageid,count:(edges.get(key)?.count??0)+1});
		}
		const offset = (Date.parse(dateKey(new Date(timestamp)))-Date.parse(start))/day;
		if (!days[offset]) continue;
		days[offset].add(pageid);
		if (domain && !evidence.has(pageid)) evidence.set(pageid,domain);
		week.add(pageid);
	}
	for (const pageid of week) {
		const key = evidence.get(pageid)||tags.get(pageid)||'unknown';
		counts[key]=(counts[key]||0)+1;
	}
	return {enabled:true,timezone,total:new Set(recent.map(v=>v.pageid)).size,recent:recent.slice(0,100),
		edges:[...edges.values()].slice(0,30),week:{start,count:week.size,days:days.map(d=>d.size),domains:counts}};
}

function handle(s:Reader, path:string, method:string, body:ReturnType<typeof JSON.parse>, snapshot:{revision:string;count:number}) {
	const now = new Date(), date = dateKey(now), timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
	const prefs = s.prefs;
	const id = Number(path.split('/').pop());
	const user = {id:s.id,display_name:'本机读者',email:null,is_guest:true,created_at:prefs.updated_at,last_seen_at:now.toISOString()};
	if (s.batch?.date!==date) delete s.batch;
	const reset = () => { delete s.batch; prefs.updated_at=new Date(Math.max(now.getTime(), Date.parse(prefs.updated_at)+1)).toISOString(); };
	switch (method+' '+path) {
		case 'POST /api/auth/guest': return {user,token:null};
		case 'GET /api/auth/me': return user;
		case 'DELETE /api/auth/me': reset(); Object.assign(s,fresh()); return {};
		case 'GET /api/auth/export': return makeBackup(s);
		case 'GET /api/device/summary': return {revision:snapshot.revision, saved:s.saved.length, visits:snapshot.count};
		case 'POST /api/device/restore': {
			if (snapshot.revision !== body.revision) throw new ApiError('本机数据已变更，请重新选择备份并确认。',409);
			const library = decodeBackup(body.file,domains.map(d=>d.id));
			library.prefs.history_version = prefs.history_version+1;
			library.prefs.history_enabled = body.enableHistory === true;
			reset();
			library.prefs.updated_at = prefs.updated_at;
			Object.assign(s,library,{id:newId()});
			return {saved:s.saved.length, visits:s.visits.length};
		}
		case 'GET /api/taxonomy': return {domains,category_labels:labels,entity_types:{},relation_sources:{},kinds:{},total_articles:0};
		case 'GET /api/preferences': return prefs;
		case 'PATCH /api/preferences':
		case 'PATCH /api/profile':
			if ('history_enabled' in body && body.history_enabled!==prefs.history_enabled) prefs.history_version++;
			Object.assign(prefs,body);
			// Appearance and digest settings should not reshuffle today's recommendations.
			if (Object.keys(body).some(k=>!['theme','weekly_digest','daily_reminder','reminder_time'].includes(k))) reset();
			return path.endsWith('profile')?interest(s):prefs;
		case 'GET /api/directory': return {enabled:true,ai_enabled:false,items:s.saved};
		case 'POST /api/directory': {
			const prev = s.saved.find(p=>p.pageid===body.pageid);
			s.saved=s.saved.filter(p=>p!==prev);
			s.saved.unshift({...body,since:prev && prev.favorite===body.favorite?prev.since:Date.now(),weight:body.favorite?3:1});
			return s.saved[0];
		}
		case 'GET /api/directory/interest': return interest(s);
		case 'POST /api/activity':
			if (!prefs.history_enabled || prefs.history_version!==body.version) throw new ApiError('历史设置已变更',409);
			s.visits.unshift({...body,timestamp:now.toISOString()});
			return {};
		case 'DELETE /api/activity': {
			const removed=s.visits.length;
			s.visits=[]; reset();
			return {removed,history_version:++prefs.history_version};
		}
		case 'GET /api/activity/recent': return {items:prefs.history_enabled?s.visits.filter(v=>v.event_type==='open').slice(0,50):[]};
		case 'GET /api/journey/directory': return report(s,now,timezone);
		case 'GET /api/recommendations/directory':
			return {enabled:true,user_id:s.id,date,timezone,version:prefs.updated_at,revision:s.batch?.revision??null,
				items:s.batch?.items??[],profile:interest(s),preferences:prefs,retain_daily:prefs.retain_daily};
		case 'POST /api/recommendations/directory':
			if (!prefs.retain_daily || body.date!==date || body.version!==prefs.updated_at || body.revision!==(s.batch?.revision??null))
				throw new ApiError('推荐设置已更新',409);
			s.batch={date,items:body.items,revision:newId()};
			return s.batch;
		case 'POST /api/recommendations/directory/feedback': {
			const previous=s.rules[body.target]??null;
			if (body.action) s.rules[body.target]=body.action;
			else delete s.rules[body.target];
			return {previous};
		}
	}
	if (method==='DELETE' && path.startsWith('/api/directory/') && id) {
		s.saved=s.saved.filter(p=>p.pageid!==id);
		delete s.rules['origin:'+id];
		return {};
	}
	if (method==='PATCH' && path.startsWith('/api/directory/interest/') && id) {
		if (body.excluded) s.rules['origin:'+id]='exclude';
		else delete s.rules['origin:'+id];
		reset();
		return {};
	}
	throw new ApiError('本机模式不支持此功能',404);
}

export function deviceRequest(path:string, options:RequestInit) {
	return new Promise<unknown>((resolve,reject)=>{
		const open=indexedDB.open('curiosity-device',1);
		open.onupgradeneeded=()=>open.result.createObjectStore('reader');
		open.onerror=()=>reject(new Error('无法打开本机存储'));
		open.onsuccess=()=>{
			const db=open.result;
			const tx=db.transaction('reader','readwrite');
			db.close();
			const store=tx.objectStore('reader');
			const read=store.get('v1');
			let result:unknown;
			read.onsuccess=()=>{
				try {
					options.signal?.throwIfAborted();
					const state:Reader=read.result??fresh();
					const expired=state.batch && state.batch.date!==dateKey(new Date());
					result=handle(state,path,options);
					if (!read.result || expired || options.method) store.put(state,'v1');
				} catch (e) { reject(e); tx.abort(); }
			};
			tx.oncomplete=()=>resolve(result);
			tx.onabort=()=>reject(new Error('本机数据未保存，请检查存储空间'));
		};
	});
}
