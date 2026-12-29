<script lang="ts">
	import { layoutSky, type Point, type Sky, type Star } from '$lib/atlas';
	import { session } from '$lib/session.svelte';
	import Icon from './Icon.svelte';

	let { sky, layout, selected, compact = false, onpick, center, local = false }: {
		sky: Sky; layout?: Sky; selected?: number; compact?: boolean; center?:number; local?:boolean;
		onpick?: (id:number)=>void;
	} = $props();
	const uid = $props.id();
	let width = $state(640), height = $state(400);
	let zoom = $state(1), dx = $state(0), dy = $state(0);
	let engaged = $state(false);
	let fullscreen = $state(false);
	let root = $state<HTMLElement>();
	let fullscreenButton = $state<HTMLButtonElement>();
	// Inline maps share a scrollable article. Until the reader focuses the map,
	// a one-finger vertical swipe belongs to the page. A tap, zoom control,
	// pinch or sideways drag claims the gesture for the map at any zoom level.
	// Leaving focus keeps an already magnified map pannable as before.
	const reading = $derived(local && !engaged && zoom <= 1.0001);
	let dragging = $state(false);
	let overview = $state<HTMLCanvasElement>();
	const full = $derived(layout ?? sky);
	const coords = $derived(layoutSky(full.nodes,full.lines,width/Math.max(1,height),center));
	const bounds = $derived.by(() => {
		let left=Infinity, right=-Infinity, top=Infinity, bottom=-Infinity;
		for (const {x,y} of coords.values()) {
			left=Math.min(x,left); right=Math.max(x,right); top=Math.min(y,top); bottom=Math.max(y,bottom);
		}
		return coords.size ? {x:(left+right)/2,y:(top+bottom)/2,w:right-left,h:bottom-top} : {x:0,y:0,w:0,h:0};
	});
	const fitX = $derived(Math.max(20,width-(compact?78:width<500?88:126))/Math.max(1,bounds.w));
	const fitY = $derived(Math.max(20,height-(compact?62:width<500?116:140))/Math.max(1,bounds.h));
	const scale = $derived(zoom*Math.min(compact?0.94:1.28,fitX,fitY));
	const horizontal = $derived(full.nodes.length>=4 ? Math.max(1,Math.min(1.65,fitX/fitY)) : 1);
	const dots = $derived.by(()=>{
		const placed=new Map<number,Point & {star:Star;r:number}>();
		for (const n of sky.nodes) {
			const p=coords.get(n.id);
			if (!p) continue;
			const minimum=full.nodes.length<60?0.46:full.nodes.length<200?0.26:0.13;
			const r = Math.min(17,(7+Math.log2(n.count+1)*2+(center===n.id?4:0)) * Math.min(1,Math.max(minimum,scale)));
			placed.set(n.id,{star:n,x:width/2+(p.x-bounds.x)*scale*horizontal+dx,
				y:height/2+(p.y-bounds.y)*scale+dy-(compact?7:15),r});
		}
		return placed;
	});
	const visible = $derived([...dots.values()].filter(p=>p.x>=-45 && p.x<=width+45 && p.y>=-30 && p.y<=height+25));
	const dense = $derived(visible.length>240);
	const buttons = $derived(dense ? visible.filter(p=>p.star.id===selected) : visible);
	const walked = $derived(new Set(sky.lines.filter(l=>l.kind==='walk').map(l=>l.from+':'+l.to)));
	const paths = $derived.by(()=>{
		return sky.lines.flatMap(l=>{
			const a=dots.get(l.from), b=dots.get(l.to);
			if (!a || !b || (l.kind==='knowledge' && walked.has(l.from+':'+l.to))) return [];
			if (Math.max(a.x,b.x)<0 || Math.min(a.x,b.x)>width || Math.max(a.y,b.y)<0 || Math.min(a.y,b.y)>height) return [];
			const len = Math.hypot(b.x-a.x,b.y-a.y);
			if (!len) return [];
			const ux=(b.x-a.x)/len,uy=(b.y-a.y)/len;
			const pad=Math.min(len/3,b.r+5);
			const mid = walked.has(l.to+':'+l.from) ? Math.min(14,len*0.18) : 0;
			const d='M'+a.x+','+a.y+' Q'+((a.x+b.x)/2-uy*mid)+','+((a.y+b.y)/2+ux*mid)+' '+(b.x-ux*pad)+','+(b.y-uy*pad);
			return [{d,knowledge:l.kind==='knowledge',lit:selected===l.from || selected===l.to}];
		});
	});
	// Thousands of SVG elements and focusable buttons can stall the browser.
	// Paint the overview in two passes and restore individual DOM nodes on zoom.
	$effect(()=>{
		if (!overview || !dense) return;
		const ctx = overview.getContext('2d');
		if (!ctx) return;
		const ratio = Math.min(2,window.devicePixelRatio || 1);
		overview.width=width*ratio;
		overview.height=height*ratio;
		ctx.scale(ratio,ratio);
		ctx.lineWidth=scale>0.25 ? 1.25 : 0.8;
		for (const kind of ['walk','knowledge']) {
			ctx.beginPath();
			ctx.strokeStyle=kind==='walk' ? '#8ee4cea3' : '#ffda94ad';
			ctx.setLineDash(kind==='walk'?[]:[3,4]);
			for (const l of sky.lines) {
				if (l.kind!==kind || (kind==='knowledge' && walked.has(l.from+':'+l.to))) continue;
				const a=dots.get(l.from), b=dots.get(l.to);
				if (!a || !b) continue;
				ctx.moveTo(a.x,a.y);
				ctx.lineTo(b.x,b.y);
			}
			ctx.stroke();
		}
		const colors = new Map<string,string>();
		for (const {star,x,y,r} of visible) {
			if (!colors.has(star.domain)) colors.set(star.domain,tint(star.domain));
			ctx.fillStyle=colors.get(star.domain)!;
			ctx.beginPath();
			ctx.arc(x,y,r,0,Math.PI*2);
			ctx.fill();
			ctx.fillStyle='#ddfffa80';
			ctx.fill();
		}
	});
	const label = (n:Star)=> {
		const chars=Array.from(n.title);
		const limit=compact ? 7 : scale<0.86 ? 6 : 8;
		let weight=0;
		for (const [i,char] of chars.entries()) {
			weight += /[ -~]/.test(char) ? 0.58 : 1;
			if (weight>limit) return chars.slice(0,i-1).join('')+'…';
		}
		return n.title;
	};
	function tint(domain:string) {
		return session.domainInfo(domain)?.color ?? '#55afaa';
	}
	// Show as many non-overlapping labels as fit, prioritizing the selection,
	// bookmarks and often-visited pages. Also reserve space for nearby stars.
	const labels = $derived.by(()=>{
		const result = new Map<number,{text:string;offset:number;above:boolean}>();
		type Box = {left:number;right:number;top:number;bottom:number};
		const boxes:Box[] = buttons.map(p=>({
			left:p.x-p.r-4,right:p.x+p.r+4,top:p.y-p.r-4,bottom:p.y+p.r+4
		}));
		const priority = (n:Star)=>n.id===selected || n.id===center ? Infinity : n.count+(n.favorite?5:n.saved?2:0);
		const font=compact?11:width<560?12:13;
		for (const p of [...buttons].sort((a,b)=>priority(b.star)-priority(a.star))) {
			const n=p.star;
			const text=(n.favorite?'★ ':n.saved?'◆ ':'')+label(n);
			const half=Array.from(text).reduce((w,c)=>w+(/[ -~]/.test(c)?0.6:1)*font,0)/2+5;
			const x=Math.max(half+2,Math.min(width-half-2,p.x));
			if (Math.abs(x-p.x)>half) continue;
			for (const above of [false,true]) {
				const top=above?p.y-p.r-8-font*1.3:p.y+p.r+8;
				const bottom=top+font*1.3;
				const left=x-half,right=x+half;
				if (top<1 || bottom>height-(compact ? 2 : 50)) continue;
				if (n.id!==selected && n.id!==center && boxes.some(b=>
					b.left<right && b.right>left && b.top<bottom && b.bottom>top)) continue;
				result.set(n.id,{text,offset:x-p.x,above});
				boxes.push({left,right,top:top-3,bottom:bottom+3});
				break;
			}
		}
		return result;
	});
	$effect(()=>{
		if (!fullscreen) return;
		const htmlOverflow = document.documentElement.style.overflow;
		const bodyOverflow = document.body.style.overflow;
		document.documentElement.style.overflow='hidden';
		document.body.style.overflow='hidden';
		function key(e:KeyboardEvent) {
			if (e.key==='Escape') { e.preventDefault(); closeFullscreen(); }
		}
		window.addEventListener('keydown',key);
		return ()=>{
			document.documentElement.style.overflow=htmlOverflow;
			document.body.style.overflow=bodyOverflow;
			window.removeEventListener('keydown',key);
		};
	});
	$effect(()=>{
		if (!local || !engaged || fullscreen || !root) return;
		function release(e:PointerEvent) {
			if (e.target instanceof Node && !root?.contains(e.target)) engaged=false;
		}
		document.addEventListener('pointerdown',release,true);
		return ()=>document.removeEventListener('pointerdown',release,true);
	});
	function engage() { if (!compact) engaged=true; }
	function toggleFullscreen() {
		engage();
		fullscreen=!fullscreen;
		if (fullscreen) fullscreenButton?.focus();
	}
	function closeFullscreen() {
		fullscreen=false;
		queueMicrotask(()=>fullscreenButton?.focus());
	}
	export function reset() { zoom=1; dx=dy=0; }
	export function locate(id:number) {
		const p=coords.get(id);
		if (!p) return;
		zoom=Math.max(zoom,Math.min(200,1/Math.max(0.0001,scale/zoom)));
		dx=(bounds.x-p.x)*scale*horizontal;
		dy=(bounds.y-p.y)*scale;
	}
	function magnify(factor:number,x=width/2,y=height/2) {
		engage();
		const next=Math.min(Math.max(5,2*zoom/Math.max(scale,0.0001)),Math.max(0.55,zoom*factor));
		const f=next/zoom;
		dx=dx*f+(x-width/2)*(1-f);
		dy=dy*f+(y-height/2+15)*(1-f);
		zoom=next;
	}
	function gestures(el:HTMLElement) {
		if (compact) return;
		const contacts=new Map<number,Point>();
		let moved=false, distance=0, starting:Point;
		const point=(e:PointerEvent)=>({x:e.clientX,y:e.clientY});
		function span() {
			const [a,b]=contacts.values();
			return Math.hypot(a.x-b.x,a.y-b.y);
		}
		function down(e:PointerEvent) {
			if (e.button!==0 || contacts.size>=2) return;
			if (!contacts.size) { starting=point(e); moved=false; }
			contacts.set(e.pointerId,point(e));
			if (contacts.size===2) { engage(); distance=span(); moved=true; }
		}
		function move(e:PointerEvent) {
			const p=contacts.get(e.pointerId);
			if (!p) return;
			if (!moved && Math.hypot(e.clientX-starting.x,e.clientY-starting.y)<5) return;
			if (reading && contacts.size===1 && e.pointerType==='touch') {
				const across=Math.abs(e.clientX-starting.x), down=Math.abs(e.clientY-starting.y);
				if (across<=down*1.15) {
					contacts.set(e.pointerId,point(e));
					moved=true;
					return;
				}
				// A sideways drag is a map gesture, not page scrolling.
				engage();
			}
			moved=dragging=true;
			el.setPointerCapture(e.pointerId);
			contacts.set(e.pointerId,point(e));
			if (contacts.size===2) {
				const [a,b]=contacts.values(),box=el.getBoundingClientRect();
				const next=span();
				if (distance>0) magnify(next/distance,(a.x+b.x)/2-box.left,(a.y+b.y)/2-box.top);
				distance=next;
			} else { dx+=e.clientX-p.x; dy+=e.clientY-p.y; }
		}
		function up(e:PointerEvent) {
			if (!contacts.delete(e.pointerId) || contacts.size) return;
			if (dragging && !visible.some(p=>p.x>=0 && p.x<=width && p.y>=0 && p.y<=height)) reset();
			dragging=false;
		}
		function click(e:MouseEvent) {
			if (moved && e.detail>0) { e.stopPropagation(); moved=false; return; }
			engage();
			if (!dense || e.target!==el) return;
			const box=el.getBoundingClientRect();
			let nearest=18, id:number|undefined;
			for (const p of visible) {
				const dist=Math.hypot(p.x-e.clientX+box.left,p.y-e.clientY+box.top);
				if (dist<nearest) { nearest=dist; id=p.star.id; }
			}
			if (id) { locate(id); onpick?.(id); }
		}
		function wheel(e:WheelEvent) {
			if (!e.ctrlKey && !e.metaKey && !e.shiftKey) return;
			e.preventDefault();
			const box=el.getBoundingClientRect();
			magnify(Math.exp(-e.deltaY*0.005),e.clientX-box.left,e.clientY-box.top);
		}
		const events=new AbortController();
		const { signal }=events;
		el.addEventListener('pointerdown',down,{signal});
		window.addEventListener('pointermove',move,{signal});
		window.addEventListener('pointerup',up,{signal});
		window.addEventListener('pointercancel',up,{signal});
		el.addEventListener('click',click,{capture:true,signal});
		el.addEventListener('wheel',wheel,{passive:false,signal});
		return ()=>events.abort();
	}
</script>

{#snippet point(n:Star,x:number,y:number,r:number,active:boolean,caption?:{text:string;offset:number;above:boolean})}
	<div class={['star',{active,unseen:n.unseen}]} style:left={x+'px'} style:top={y+'px'}
		style:--tint={tint(n.domain)} style:--size={r*2+'px'}>
		{#if compact}
			<i></i>
			{#if caption}<span aria-hidden="true" class={{above:caption.above}} style:margin-left={caption.offset+'px'}>{caption.text}</span>{/if}
		{:else}
			<button type="button" aria-pressed={active} data-star={n.id}
				aria-label={n.title+(n.unseen?'，待探索':'，打开 '+n.count+' 次')} title={n.title}
				onclick={()=>onpick?.(n.id)}>
				<i></i>
				{#if caption}<span aria-hidden="true" class={{above:caption.above}} style:margin-left={caption.offset+'px'}>{caption.text}</span>{/if}
			</button>
		{/if}
	</div>
{/snippet}

<div bind:this={root} class={['night',{compact,local,fullscreen}]}
	role={fullscreen?'dialog':'group'} aria-modal={fullscreen?'true':undefined}
	aria-label={fullscreen?'全屏知识星图':compact?'星图缩略图':local?'附近的词条':'互动知识星图'}>
	<div class={['sky-field',{dragging,reading}]} bind:clientWidth={width} bind:clientHeight={height} {@attach gestures}>
		{#if dense}
		<canvas bind:this={overview} aria-hidden="true"></canvas>
		{:else}
		<svg width="100%" height="100%" aria-hidden="true">
			<defs>
				<marker id={uid+'-tip'} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
					<path d="M0 0L8 4L0 8L2 4Z" fill="#8ee4ce"/>
				</marker>
			</defs>
			<g class="lines">
				{#each paths as line}
					<path d={line.d} class={{knowledge:line.knowledge,lit:line.lit}}
						marker-end={line.knowledge || scale<0.42 ? undefined : 'url(#'+uid+'-tip)'}/>
				{/each}
			</g>
		</svg>
		{/if}
		{#each buttons as p (p.star.id)}
			{@render point(p.star, p.x, p.y, p.r, p.star.id===selected, labels.get(p.star.id))}
		{/each}
	</div>
	{#if !compact}
		<div class="tools">
			<button aria-label="放大星图" onclick={()=>magnify(1.42)}><Icon name="plus" size={16}/></button>
			<button aria-label="缩小星图" onclick={()=>magnify(1/1.42)}><Icon name="minus" size={16}/></button>
			<button aria-label="重置视图" title="重置视图" onclick={()=>{engage();reset();}}><Icon name="compass" size={17}/></button>
			<button class="fullscreen-toggle" bind:this={fullscreenButton}
				aria-label={fullscreen?'退出全屏':'全屏查看星图'} title={fullscreen?'退出全屏':'全屏查看星图'}
				aria-pressed={fullscreen} onclick={toggleFullscreen}>
				<Icon name={fullscreen?'collapse':'expand'} size={16}/>
			</button>
		</div>
		<div class="caption" aria-hidden="true">
			{#if sky.lines.some(l=>l.kind==='walk')}<span>已走路径</span>{/if}
			{#if sky.lines.some(l=>l.kind==='knowledge')}<span class="inferred">百科关联</span>{/if}
			{#if sky.nodes.some(n=>n.unseen)}<span class="open">待探索</span>{/if}
		</div>
	{/if}
</div>

<style>
	.night { position:relative; overflow:hidden; isolation:isolate; border-radius:20px; height:clamp(350px,53vh,625px);
		color:#ebfff8; background:radial-gradient(ellipse at 40% 36%,#164350 0%,transparent 67%),linear-gradient(130deg,#112c3d,#0c2131); }
	.night.compact { height:100%; min-height:148px; border-radius:14px; }
	.night.local { height:clamp(300px,42vh,430px); }
	.sky-field { position:absolute; inset:0; cursor:grab; user-select:none; touch-action:none;
		background-image:radial-gradient(#a9deda2b 0.9px,transparent 1px); background-size:23px 23px; }
	.sky-field.reading { touch-action:pan-y; }
	.compact .sky-field { cursor:inherit; touch-action:auto; pointer-events:none; }
	.sky-field::before,.sky-field::after { content:''; position:absolute; top:49%; left:50%; width:min(80%,480px); aspect-ratio:1;
		border:1px solid #aad9ef12; border-radius:50%; transform:translate(-50%,-50%); pointer-events:none; }
	.sky-field::after { width:min(57%,345px); border-style:dashed; }
	.dragging { cursor:grabbing; }
	svg { position:absolute; inset:0; pointer-events:none; }
	canvas { width:100%; height:100%; pointer-events:none; }
	.lines path { fill:none; stroke:#86d7c6; stroke-width:1.6; opacity:0.78; }
	.lines .knowledge { stroke:#ffda94; stroke-dasharray:4 5; }
	.lines .lit { opacity:1; stroke-width:2.2; }
	.star { position:absolute; --color:color-mix(in srgb, var(--tint) 58%,#e4fffe); pointer-events:none; }
	.star button,.star i { position:absolute; left:0; top:0; transform:translate(-50%,-50%); border-radius:50%; }
	.star button { width:clamp(24px,calc(2.2 * var(--size)),44px); height:clamp(24px,calc(2.2 * var(--size)),44px); pointer-events:auto; }
	.star button i { left:50%; top:50%; }
	.star i { width:var(--size); height:var(--size); display:block; background:var(--color);
		border:1.5px solid #e7ffff; box-shadow:0 0 0 5px color-mix(in srgb,var(--color) 13%,transparent),0 0 20px color-mix(in srgb,var(--color) 56%,transparent); }
	.unseen i { background:#143244; border:2px solid #ffda94; box-shadow:0 0 0 4px #ffda9415; }
	.star span { position:absolute; top:calc(var(--origin, 0px) + var(--size) / 2 + 8px); left:var(--origin, 0px); width:max-content; transform:translateX(-50%);
		font-size:13px; font-weight:600; text-shadow:0 1px 4px #081827,0 0 6px #081827; line-height:1.3; }
	.star button span { --origin:50%; }
	.star span.above { top:auto; bottom:calc(var(--origin, 0px) + var(--size) / 2 + 8px); }
	.star.active,.star:focus-within,.star:hover { z-index:2; }
	.star.active i,.star button:hover i,.star button:focus-visible i { outline:1.5px solid #dbfff2; outline-offset:6px; background:#91f8ce; }
	.unseen button:hover i,.unseen button:focus-visible i { background:#143244; outline-color:#ffda94; }
	.star.active span { color:#afffda; font-weight:800; }
	.compact .star span { font-size:11px; }
	.tools,.caption { display:flex; position:absolute; align-items:center; z-index:3; }
	.tools { bottom:12px; right:12px; border:1px solid #cbffef36; background:#0a2132e8; border-radius:12px; }
	.tools button { width:36px; height:36px; display:grid; place-items:center; }
	.tools .fullscreen-toggle { display:none; }
	.tools button:hover { color:#94f7ce; }
	.caption { left:16px; bottom:16px; gap:2px 12px; max-width:calc(100% - 182px); flex-wrap:wrap; font-size:11px; color:#d0e7ed; pointer-events:none; }
	.caption span { display:flex; align-items:center; gap:5px; }
	.caption span::before { content:''; width:16px; border-top:2px solid #86d7c6; }
	.caption .inferred::before { border-top:2px dashed #ffda94; }
	.caption .open::before { width:9px; height:9px; border:1px solid #ffda94; border-radius:50%; }
	@media(max-width:620px) {
		.night:not(.compact) { height:clamp(268px,40svh,362px); border-radius:16px; }
		.caption { gap:2px 9px; font-size:10px; bottom:11px; left:12px; }
		.star span { font-size:12px; }
	}
	@media(max-width:767px),(hover:none) and (pointer:coarse) {
		.tools .fullscreen-toggle { display:grid; }
	}
	.night.fullscreen { position:fixed; inset:0; z-index:85; width:100vw; height:100vh; height:100dvh;
		border-radius:0; overscroll-behavior:contain; }
	.night.fullscreen .tools { right:calc(12px + env(safe-area-inset-right)); bottom:calc(12px + env(safe-area-inset-bottom)); }
	.night.fullscreen .caption { left:calc(16px + env(safe-area-inset-left)); bottom:calc(16px + env(safe-area-inset-bottom));
		max-width:calc(100% - 182px - env(safe-area-inset-left) - env(safe-area-inset-right)); }
	.night.fullscreen .tools .fullscreen-toggle { display:grid; }
	@media(prefers-reduced-motion:no-preference) {
		.star.active i { animation:light 1.1s ease-out both; }
		@keyframes light { from { box-shadow:0 0 0 14px #b5ffdb66,0 0 42px #abeedc; } }
	}
</style>
