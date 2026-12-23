import type { Visit } from './types';
import type { Hit, Saved } from './wiki';
import type { PageRef } from './trail.svelte';

export interface Step extends Visit {
	event_id: string;
	parent_id: string | null;
	domain?: string | null;
}
export type Evidence = { from: number; to: number; reason: string };
export type Line = Evidence & { kind: 'walk' | 'knowledge'; at: number; count: number; visits?:number[] };
export type Star = {
	id: number; title: string; domain: string; first: number; last: number; count: number;
	saved: boolean; favorite: boolean; component: number; unseen?: boolean;
};
export type Journey = { id: string; steps: Step[]; pages: Set<number>; last: number };
export type Sky = { nodes: Star[]; lines: Line[] };
export type Atlas = Sky & {
	steps: Step[]; byEvent: Map<string, Step>; byId: Map<number, Star>; paths: Journey[];
	components: number; bridges: {id:number; at:number; groups:number}[];
};

// The device previously stored only the source page. Never infer an edge
// from adjacent timestamps. Input and output are chronological.
export function lineage(events: Step[]) {
	const latest = new Map<number, string>();
	return events.map(event => {
		const anchor = event.event_type === 'read' ? event.pageid :
			event.source === 'related' ? event.from_pageid : null;
		const parent_id = event.parent_id || (anchor && latest.get(anchor)) || null;
		if (event.event_type === 'open') latest.set(event.pageid, event.event_id);
		return { ...event, parent_id };
	});
}

// Reconstruct the active breadcrumb, preserving the entire branch tree in byEvent.
// A back/resume references an earlier open of the SAME page, not a new edge.
export function routeTo(atlas: Atlas, target: Step): PageRef[] {
	const chain: Step[] = [];
	const seen = new Set<string>();
	let event: Step | undefined = target;
	while (event && !seen.has(event.event_id)) {
		seen.add(event.event_id);
		if (event.pageid !== chain.at(-1)?.pageid) chain.push(event);
		event = event.parent_id ? atlas.byEvent.get(event.parent_id) : undefined;
	}
	const route: PageRef[] = [];
	const index = new Map<number,number>();
	for (const s of chain.reverse()) {
		const earlier = index.get(s.pageid);
		if (earlier !== undefined) {
			while (route.length > earlier) index.delete(route.pop()!.pageid);
		}
		index.set(s.pageid,route.length);
		route.push({ pageid:s.pageid, qid:s.qid, title:atlas.byId.get(s.pageid)!.title,
			source:s.source, eventId:s.event_id, fromPageid:s.from_pageid ?? undefined });
	}
	return route;
}

export function buildAtlas(events: Step[], titles = new Map<number,string>(), saved: Saved[] = [],
		evidence: Evidence[] = [], domains = new Map<number,string>()): Atlas {
	const steps = events.filter(e => e.event_type === 'open');
	const byEvent = new Map<string,Step>();
	const byId = new Map<number,Star>();
	const membership = new Map<string,Journey>();
	const paths: Journey[] = [];
	const bookmarks = new Map(saved.map(item => [item.pageid,item]));
	const edges = new Map<string,Line>();
	for (const [i,s] of steps.entries()) {
		const id = s.pageid;
		const item = bookmarks.get(id);
		let star = byId.get(id);
		if (!star) {
			star = { id, title:titles.get(id) || item?.title || '词条 #' + id,
				first:i, last:i, count:0, component:id, domain:domains.get(id) || 'unknown',
				saved:!!item, favorite:!!item?.favorite };
			byId.set(id,star);
		}
		star.count++;
		star.last = i;
		if (s.domain) star.domain = s.domain;
		const parent = s.parent_id ? byEvent.get(s.parent_id) : undefined;
		const linked = s.source === 'related' && parent && parent.pageid === s.from_pageid && parent.pageid !== id;
		const returnVisit = (s.source === 'resume' || s.source === 'back') && parent?.pageid === id;
		let journey = parent && (linked || returnVisit) ? membership.get(parent.event_id) : undefined;
		if (!journey) {
			journey = {id:s.event_id, steps:[], pages:new Set(), last:i};
			paths.push(journey);
		}
		journey.steps.push(s);
		journey.last = i;
		journey.pages.add(id);
		membership.set(s.event_id,journey);
		byEvent.set(s.event_id,s);
		if (linked && parent) {
			const key = parent.pageid + ':' + id;
			const existing = edges.get(key);
			if (existing) { existing.count++; existing.visits!.push(i); }
			else edges.set(key,{from:parent.pageid,to:id,kind:'walk',at:i,count:1,visits:[i],reason:'探索路径'});
		}
	}
	for (const e of evidence) {
		const a = byId.get(e.from), b = byId.get(e.to);
		if (!a || !b || a === b) continue;
		const key = 'k:' + e.from + ':' + e.to;
		if (!edges.has(key)) edges.set(key,{...e,kind:'knowledge',count:1,at:Math.max(a.first,b.first)});
	}

	// Connect only at the moment both endpoints have appeared. Count the
	// pre-existing groups a new page joins, excluding the new page itself.
	const lines = [...edges.values()];
	const parent = new Map<number,number>();
	function find(id: number) {
		let root = id;
		while (parent.has(root)) root = parent.get(root)!;
		if (id !== root) parent.set(id,root);
		return root;
	}
	const bridges: Atlas['bridges'] = [];
	let components = byId.size;
	const ordered = [...lines].sort((a,b) => a.at-b.at);
	for (let i=0; i<ordered.length;) {
		const at = ordered[i].at;
		const id = steps[at].pageid;
		const fresh = byId.get(id)!.first === at;
		const groups = new Set<number>();
		if (!fresh) groups.add(find(id));
		while (i<ordered.length && ordered[i].at === at) {
			const l = ordered[i++];
			groups.add(find(l.from === id ? l.to : l.from));
		}
		if (groups.size >= 2) bridges.push({id,at,groups:groups.size});
		for (const group of groups) {
			const root = find(id);
			if (root !== group) { parent.set(group,root); components--; }
		}
	}
	for (const n of byId.values()) n.component = find(n.id);
	return {steps,byEvent,byId,nodes:[...byId.values()],lines,components,bridges,paths:paths.sort((a,b)=>b.last-a.last)};
}

export type Layer = 'all' | 'walk' | 'knowledge';
export function project(atlas: Atlas, end: number, domain = '', layer: Layer = 'all', since = 0): Sky {
	const partial = end < atlas.steps.length || since > 0;
	const view = new Map<number,Star>();
	if (partial) {
		for (let i=since;i<end && i<atlas.steps.length;i++) {
			const id = atlas.steps[i].pageid;
			const n = view.get(id) ?? {...atlas.byId.get(id)!,count:0,first:i};
			n.last = i;
			n.count++;
			view.set(id,n);
		}
	}
	const nodes = [...(partial ? view : atlas.byId).values()].filter(n=>!domain || n.domain===domain);
	const ids = new Set(nodes.map(n=>n.id));
	const lines:Line[]=[];
	for (const l of atlas.lines) {
		if ((layer!=='all' && layer!==l.kind) || !ids.has(l.from) || !ids.has(l.to)) continue;
		if (!partial || l.kind==='knowledge') lines.push(l);
		else {
			const visits=(l.visits ?? [l.at]).filter(i=>i>=since && i<end);
			if (visits.length) lines.push({...l,at:visits[0],count:visits.length,visits});
		}
	}
	return {nodes,lines};
}

// A candidate must be linked by two actually separate components.
export function recommendBridges(atlas: Atlas, candidates: Map<number,Hit[]>) {
	const first = new Map<number,number>();
	const matches = new Map<number,Hit & { origins:number[] }>();
	for (const [origin,hits] of candidates) {
		const star = atlas.byId.get(origin);
		if (!star) continue;
		for (const hit of hits) {
			if (atlas.byId.has(hit.pageid) || !hit.pageid || matches.has(hit.pageid)) continue;
			const other = first.get(hit.pageid);
			if (!other) first.set(hit.pageid,origin);
			else if (atlas.byId.get(other)?.component !== star.component)
				matches.set(hit.pageid,{...hit,origins:[other,origin]});
		}
	}
	return [...matches.values()];
}

export type Point = {x:number; y:number};

// Give each branch a sector around the middle of the longest route. Then
// relax nearby points and edges so cross-links don't run through a row of
// unrelated titles. This bounded pass is only used for small components.
function spreadBranches(coords:Map<number,Point>, neighbours:Map<number,Set<number>>) {
	const ids=[...coords.keys()];
	function from(start:number) {
		const list=[start], parent=new Map([[start,start]]);
		for (const id of list) {
			for (const peer of neighbours.get(id)!) {
				if (parent.has(peer) || !coords.has(peer)) continue;
				parent.set(peer,id);
				list.push(peer);
			}
		}
		return {list,parent};
	}
	const a=from(ids[0]).list.at(-1)!;
	const far=from(a);
	const diameter=[far.list.at(-1)!];
	while (diameter.at(-1)!==a) diameter.push(far.parent.get(diameter.at(-1)!)!);
	const root=diameter[Math.floor(diameter.length/2)];
	const {list,parent}=from(root);
	const size=new Map(ids.map(id=>[id,1]));
	for (let i=list.length-1;i>0;i--) {
		const p=parent.get(list[i])!;
		size.set(p,size.get(p)!+size.get(list[i])!);
	}
	function place(id:number,angle:number) {
		const point=coords.get(id)!;
		const children=[...neighbours.get(id)!].filter(n=>n!==id && parent.get(n)===id);
		const span=id===root ? Math.PI*2 : Math.min(4.5,(children.length-1)*1.8);
		const weight=children.reduce((sum,n)=>sum+Math.sqrt(size.get(n)!),0);
		let start=angle-span/2;
		for (const child of children) {
			const arc=span*Math.sqrt(size.get(child)!)/weight;
			const dir=start+arc/2+(children.length===1 ? 0.35 : 0);
			start+=arc;
			const p=coords.get(child)!;
			p.x=point.x+112*Math.cos(dir);
			p.y=point.y+112*Math.sin(dir);
			place(child,dir);
		}
	}
	coords.set(root,{x:0,y:0});
	place(root,-0.27);
	const points=ids.map(id=>coords.get(id)!);
	const pairs=ids.flatMap(id=>[...neighbours.get(id)!].filter(other=>other>id && coords.has(other))
		.map(other=>[coords.get(id)!,coords.get(other)!]));
	for (let pass=0;pass<36;pass++) {
		for (const [a,b] of pairs) {
			const x=b.x-a.x,y=b.y-a.y;
			const force=Math.max(0,1-115/Math.sqrt(x*x+y*y+1))*0.18;
			a.x+=x*force; a.y+=y*force; b.x-=x*force; b.y-=y*force;
		}
		for (let i=0;i<points.length;i++) {
			const p=points[i];
			p.x*=0.99; p.y*=0.985;
			for (let j=i+1;j<points.length;j++) {
				const q=points[j];
				const x=p.x-q.x || 0.1, y=p.y-q.y || 0.1;
				const d=x*x+y*y;
				if (d>140*140) continue;
				const push=(140/Math.sqrt(d)-1)*0.24;
				p.x+=x*push; p.y+=y*push; q.x-=x*push; q.y-=y*push;
			}
		}
	}
	for (const p of points) { p.x*=1.16; p.y*=0.83; }
}

// Arrange each connected component independently. Place neighbours in adjoining
// rings, then pack component boxes. Isolated visits get their own space too.
export function layoutSky(nodes: Star[], lines: Line[], aspect = 1.6, center?: number) {
	const neighbours = new Map(nodes.map(n=>[n.id,new Set<number>()]));
	for (const l of lines) {
		neighbours.get(l.from)?.add(l.to);
		neighbours.get(l.to)?.add(l.from);
	}
	const order = [...nodes].sort((a,b) => Number(b.id===center)-Number(a.id===center) ||
		neighbours.get(b.id)!.size-neighbours.get(a.id)!.size || a.first-b.first);
	const seen = new Set<number>();
	const boxes: {coords:Map<number,Point>; width:number; height:number}[] = [];
	for (const {id} of order) {
		if (seen.has(id)) continue;
		seen.add(id);
		const coords = new Map<number,Point>([[id,{x:0,y:0}]]);
		let ring = [id], radius = 0, level = 0;
		while (ring.length) {
			const next: number[] = [];
			for (const member of ring) {
				for (const peer of neighbours.get(member) ?? []) {
					if (!seen.has(peer) && neighbours.has(peer)) { next.push(peer); seen.add(peer); }
				}
			}
			// Split high-degree rings and very long paths so the drawing remains compact.
			let offset = 0;
			while (offset < next.length) {
				level++;
				radius = level * 112;
				const count = Math.min(next.length-offset,Math.floor(2*Math.PI*radius/120));
				for (let j=0;j<count;j++) {
					const angle = Math.PI*2*j/count + (count===1 ? level*0.78-0.98 : level%2 ? -0.32 : 0.32);
					coords.set(next[offset+j],{x:radius*1.22*Math.cos(angle),y:radius*0.89*Math.sin(angle)});
				}
				offset += count;
			}
			ring = next;
		}
		const spread=!center && coords.size>=4 && coords.size<=96 && nodes.length<=600;
		if (spread) spreadBranches(coords,neighbours);
		const points = [...coords.values()];
		const longest = Math.ceil(Math.sqrt(coords.size * aspect));
		if (!spread && level > longest+1) {
			let i=0;
			for (const point of points) {
				const row = Math.floor(i/longest);
				point.x = (row%2 ? longest-1-i%longest : i%longest)*130;
				point.y = row*100 + (i%2)*15;
				i++;
			}
		}
		let minX=0,maxX=0,minY=0,maxY=0;
		for (const p of points) {
			minX=Math.min(minX,p.x); maxX=Math.max(maxX,p.x);
			minY=Math.min(minY,p.y); maxY=Math.max(maxY,p.y);
		}
		for (const p of points) { p.x-=minX; p.y-=minY; }
		boxes.push({coords,width:maxX-minX+148,height:maxY-minY+112});
	}
	const total = boxes.reduce((n,b)=>n+b.width*b.height,0);
	const target = Math.sqrt(total*aspect);
	const result = new Map<number,Point>();
	let x=0,y=0,h=0;
	for (const box of boxes) {
		if (x && x+box.width>target+60) { x=0; y+=h; h=0; }
		for (const [id,p] of box.coords) result.set(id,{x:x+p.x,y:y+p.y});
		h=Math.max(h,box.height);
		x+=box.width;
	}
	return result;
}
