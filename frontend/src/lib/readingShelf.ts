import { readings } from './readings';
import type { Entry, Saved } from './wiki';

export const readingGroups = [...new Set(readings.map(r=>r.group))];
const byId = new Map(readings.map(r=>[r.pageid,r]));

export function localEntry(pageid:number, saved:Saved[]): Entry | undefined {
	// Prefer the reader's own copy, including its particular source revision.
	const copy = saved.find(s=>s.pageid===pageid);
	if (copy) return copy;
	const book = byId.get(pageid);
	if (!book) return;
	const {title,revision,summary,qid} = book;
	return {pageid,title,revision,summary,qid,description:'',favorite:false,adapted:true};
}

export function localLinks(id:number) {
	const book = byId.get(id);
	return book ? book.links.flatMap(pageid=>byId.get(pageid) ?? []) : [];
}

export function findReadings(query:string, saved:Saved[]) {
	const normalize = (text:string)=>text.normalize('NFKC').toLowerCase().replace(/[《》\s]/g,'');
	const term = normalize(query);
	const candidates = new Map([...readings,...saved].map(item=>[item.pageid,item]));
	const matches = (value:string)=>normalize(value).includes(term);
	return [...candidates.values()].flatMap(item=>{
		const alt = byId.get(item.pageid)?.aliases ?? '';
		const score = matches(item.title) || matches(alt) ? 2 : matches(item.summary) ? 1 : 0;
		return score ? [{title:item.title,pageid:item.pageid,score}] : [];
	}).sort((a,b)=>b.score-a.score);
}
