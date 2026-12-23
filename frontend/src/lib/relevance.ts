import { Converter } from 'opencc-js/t2cn';

type Context = {
	title: string;
	summary: string;
	description?: string;
	categories?: readonly string[];
	links?: readonly string[];
};

type Match = {
	title: string;
	name?: string;
	description?: string;
	summary?: string;
	reason?: string;
	explicit?: boolean;
	corroborated?: boolean;
	ambiguous?: boolean;
};

let simplify: ReturnType<typeof Converter> | undefined;
let segmenter: Intl.Segmenter | undefined;
const ignore = new Set(['这个','这些','其中','主要','可以','被称','作为','以及','一种','一个','使用','也是','属于','中国','中华人民共和国','包括','来自','世界','之一','称为','the','and','for','with','this','from']);

export function canonical(value:string) {
	simplify ??= Converter({from:'t',to:'cn'});
	return simplify(value.normalize('NFKC')).toLowerCase().replace(/[《》「」]/g,'').replace(/\s+/g,' ').trim();
}

function tokens(text:string) {
	const words: string[] = [];
	// Preserve C++ and C# as single terms. Han bigrams also recover names whose
	// boundaries the platform's word dictionary does not recognize.
	for (const [part] of text.matchAll(/\p{Script=Han}+|[a-z][a-z0-9]*(?:\+\+|#)?/gu)) {
		if (/^[a-z]/.test(part)) {
			if (!ignore.has(part)) words.push(part);
			continue;
		}
		if (part.length < 2 || ignore.has(part)) continue;
		if (typeof Intl.Segmenter === 'function') {
			segmenter ??= new Intl.Segmenter('zh',{granularity:'word'});
			for (const {segment} of segmenter.segment(part)) {
				if (segment.length >= 2 && !ignore.has(segment)) words.push(segment);
			}
		}
		for (let i=1; i<part.length; i++) {
			const pair = part.slice(i-1,i+1);
			if (!ignore.has(pair)) words.push(pair);
		}
	}
	return words;
}

function add(frequencies:Map<string,number>, text:string, weight:number) {
	for (const word of tokens(text)) frequencies.set(word,(frequencies.get(word) ?? 0) + weight);
}

// Rank only the supplied candidates. No titles or queries are sent elsewhere,
// and no cross-article index survives the call. A tie retains the source order.
export function rankRelated<T extends Match>(source:Context, items:T[]):T[] {
	if (items.length < 2 || !source.summary?.trim()) return items;
	try {
		const title = canonical(source.title);
		const lead = canonical(source.summary.slice(0,600));
		const query = new Map<string,number>();
		add(query,title,4);
		add(query,canonical(source.description ?? ''),2);
		add(query,lead,1);
		// Opening definitions identify the subject. Later biographical details
		// and incidental categories (birth year, location) are weaker signals.
		const opening = lead.split(/[。！？\n]/,1)[0];
		const focus = new Set(tokens(opening + ' ' + title));
		add(query,opening,2);
		for (const category of source.categories ?? []) {
			const name = canonical(category.replace(/^[^:]+:/,''));
			for (const word of new Set(tokens(name))) {
				if (query.has(word)) query.set(word,query.get(word)!+1);
			}
		}
		if (!query.size) return items;

		const links = new Set(source.links?.map(canonical));
		const occurrences = new Map<string,number>();
		let total = 0;
		const docs = items.map(item=>{
			const names = new Set([canonical(item.title)]);
			if (item.name) names.add(canonical(item.name));
			const description = canonical(item.description ?? '');
			const snippet = canonical(item.summary?.slice(0,180) ?? '');
			const evidence = canonical(item.reason ?? '');
			const tf = new Map<string,number>();
			for (const name of names) add(tf,name,3);
			add(tf,description,1.6);
			add(tf,snippet,1);
			if (!item.name) add(tf,evidence,0.45);
			const length = [...tf.values()].reduce((a,b)=>a+b,0);
			total += length;
			for (const word of tf.keys()) {
				if (query.has(word)) occurrences.set(word,(occurrences.get(word) ?? 0)+1);
			}
			const mentioned = [...names].some(name=>name.length>=2 && lead.includes(name));
			const linked = [...names].some(name=>links.has(name));
			const reverse = title.length>=2 && (snippet.includes(title) || description.includes(title));
			const sameSubject = title.length>=2 && [...names].some(name=>name.includes(title));
			return {item,tf,length,mentioned,linked,reverse,sameSubject};
		});

		// BM25 term saturation and length normalization over this candidate set.
		const average = total / docs.length || 1;
		const k1 = 1.2, b = 0.75;
		const scored = docs.map(({item,tf,length,mentioned,linked,reverse,sameSubject})=>{
			const norm = k1*(1-b+b*length/average);
			let lexical = 0, matches = 0;
			for (const [word,freq] of tf) {
				const count = occurrences.get(word);
				if (!count) continue;
				const idf = Math.log(1 + (docs.length-count+0.5)/(count+0.5));
				lexical += idf * freq*(1+k1)/(freq+norm) * Math.log1p(query.get(word)!);
				if (focus.has(word)) matches++;
			}
			// Bound the amount of credit a long description can earn. Preserve
			// subject-level matches even when a peer lacks a description.
			let score = lexical/(lexical+10);
			if (!item.name) score += 0.2*Math.min(2,matches);
			if (mentioned) score += item.name ? 0.15 : 0.35;
			if (reverse) score += 0.2;
			if (sameSubject) score += 0.6;
			if (linked && !item.name) score += 0.15;
			if (item.corroborated) score += 0.15;
			if (item.ambiguous) score *= 0.25;
			return {item,score,priority:Number(!!item.explicit)};
		});
		return scored.sort((a,b)=>b.priority-a.priority || b.score-a.score).map(row=>row.item);
	} catch {
		// A missing language feature must not hide the original working links.
		return items;
	}
}
