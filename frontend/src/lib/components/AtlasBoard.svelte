<script lang="ts">
	import { tick } from 'svelte';
	import { project, routeTo, type Atlas, type Layer, type Star, type Step } from '$lib/atlas';
	import { session } from '$lib/session.svelte';
	import { trail } from '$lib/trail.svelte';
	import { sourceLabels } from '$lib/reading';
	import SkyCanvas from './SkyCanvas.svelte';
	import Icon from './Icon.svelte';

	let { atlas, inPath=false, onpath, initial=undefined }: {
		atlas:Atlas; inPath?:boolean; onpath?:(id:string)=>void; initial?:number;
	} = $props();
	let canvas = $state<SkyCanvas>();
	let selected = $state<number>();
	let end = $state<number>();
	let playing = $state(false);
	let domain = $state('');
	let layer = $derived<Layer>(inPath ? 'walk' : 'all');
	let days = $state(0);
	let query = $state('');
	let indexOpen = $state(false);
	let indexLimit = $state(80);
	const total = $derived(atlas.steps.length);
	const day = 86400000;
	const since = $derived.by(()=>{
		if (!days) return 0;
		const cutoff = Date.now()-days*day;
		const i = atlas.steps.findIndex(s=>Date.parse(s.timestamp)>=cutoff);
		return i<0 ? total : i;
	});
	const layout = $derived(project(atlas,total,domain,layer,since));
	// Keep the slider and playback on visits matching the current view. Map
	// those positions back to the original event order for path reconstruction.
	const timeline = $derived.by(()=>{
		const positions:number[]=[];
		for (let i=since;i<total;i++) {
			if (!domain || atlas.byId.get(atlas.steps[i].pageid)?.domain===domain) positions.push(i+1);
		}
		return positions;
	});
	const position = $derived(Math.min(end ?? timeline.length,timeline.length));
	const cursor = $derived(timeline[position-1] ?? total);
	const sky = $derived(cursor===total ? layout : project(atlas,cursor,domain,layer,since));
	const now = $derived(atlas.steps[cursor-1]);
	const current = $derived(sky.nodes.find(n=>n.id===(selected ?? initial ?? now?.pageid)) ?? sky.nodes.at(-1));
	const domains = $derived([...new Set(atlas.nodes.map(n=>n.domain))]);
	const choices = $derived.by(()=>{
		const term=query.trim().toLocaleLowerCase();
		const exact=(n:Star)=>Number(String(n.id)===term || n.title.toLocaleLowerCase()===term);
		return sky.nodes.filter(n=>!term || n.title.toLocaleLowerCase().includes(term) || String(n.id)===term)
			.sort((a,b)=>(term ? exact(b)-exact(a) : 0) || b.last-a.last);
	});
	const names = (id:number) => atlas.byId.get(id)?.title ?? '词条 #'+id;
	const domainName = (key:string)=>key==='unknown'?'未分类':session.domainName(key);
	const stamp = (s:Step) => new Date(s.timestamp).toLocaleString('zh-CN',{year:'numeric',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
	const connections = $derived.by(()=>{
		const peers = new Map<number,{id:number;outgoing:boolean;incoming:boolean;details:string[]}>();
		for (const line of sky.lines) {
			if (line.from!==current?.id && line.to!==current?.id) continue;
			const outgoing=line.from===current.id;
			const id=outgoing?line.to:line.from;
			const peer=peers.get(id) ?? {id,outgoing:false,incoming:false,details:[] as string[]};
			if (outgoing) peer.outgoing=true;
			else peer.incoming=true;
			const reason=line.kind==='walk' ? (outgoing?'走向':'来自')+' '+line.count+' 次' :
				(outgoing?'指向':'来自')+' · '+line.reason;
			peer.details.push(reason);
			peers.set(id,peer);
		}
		return [...peers.values()];
	});
	const bridge = $derived(atlas.bridges.findLast(b=>b.id===current?.id && b.at<cursor && b.at>=since));
	const lastPath = $derived(current && atlas.paths.find(p=>p.steps.includes(atlas.steps[current!.last])));
	let showAll = $state(false);
	let info = $state<HTMLElement>();

	function pick(id:number,locate=false) {
		playing = false;
		selected = id;
		query = '';
		showAll = false;
		if (locate) canvas?.locate(id);
		if (window.innerWidth<=1050) void tick().then(()=>info?.scrollIntoView({block:'nearest'}));
	}
	function seek(at:number) {
		selected = atlas.steps[timeline[at-1]-1]?.pageid;
		end = at;
		showAll = false;
	}
	function reset() {
		playing = false;
		selected = end = undefined;
		query = '';
		showAll = false;
		indexLimit=80;
		canvas?.reset();
	}
	function play() {
		if (playing) { playing=false; return; }
		canvas?.reset();
		if (position>=timeline.length) seek(1);
		playing=true;
	}
	$effect(()=>{
		if (!playing) return;
		if (position>=timeline.length) { playing=false; return; }
		const id = setTimeout(()=>seek(position+1),Math.max(120,Math.min(1100,35000/timeline.length)));
		return ()=>clearTimeout(id);
	});
	async function highlight(id:number) {
		domain=''; layer='all'; days=0;
		reset();
		await tick();
		pick(id,true);
	}
</script>

{#snippet nodeInfo(n:Star)}
	<aside aria-label="词条足迹">
		<header bind:this={info}>
			<div class="type"><i style:background={session.domainInfo(n.domain)?.color || '#55afaa'}></i>{domainName(n.domain)}
				{#if n.favorite} · ★ 特别喜欢{:else if n.saved} · ◆ 已收藏{/if}</div>
			<h2>{n.title}</h2>
			{#if session.prefs?.history_enabled}
				<p>打开 {n.count} 次 · {sourceLabels[atlas.steps[n.last].source]}</p>
				<small>{n.count>1 || atlas.byId.get(n.id)?.first!==n.first?'最近打开':'首次打开'} · {stamp(atlas.steps[n.last])}</small>
			{/if}
		</header>
		<div class="go">
			<a class="btn btn--primary btn--sm" href={'/article/'+n.id+'?graph=1'}
				onclick={e=>trail.resume(e,routeTo(atlas,atlas.steps[n.last]))}>继续探索 →</a>
			{#if !inPath && onpath && lastPath}
				<button class="text-link" onclick={()=>onpath?.(lastPath!.id)}>查看路径</button>
			{/if}
		</div>
		{#if bridge && !domain && layer==='all' && !days}
			<p class="moment"><Icon name="sparkle" size={16}/>{n.title} 连接了 {bridge.groups} 片原本分开的区域。</p>
		{:else if n.count>1 && session.prefs?.history_enabled}
			<p class="moment">你在 {stamp(atlas.steps[atlas.byId.get(n.id)!.first])} 第一次遇见这个词条。</p>
		{/if}
		<h3>与它相连</h3>
		{#each connections.slice(0,showAll ? connections.length : 5) as peer}
			<button class="connection" onclick={()=>pick(peer.id,true)}>
				<small>{peer.details.join(' / ')}</small>
				{names(peer.id)} {peer.outgoing && peer.incoming ? '↔' : peer.outgoing ? '→' : '←'}
			</button>
		{:else}
			<p>当前视图中还没有连线。打开词条，顺着其中的链接继续探索。</p>
		{/each}
		{#if connections.length>5}
			<button class="text-link" onclick={()=>showAll=!showAll}>{showAll?'收起':'查看全部 '+connections.length+' 个相邻词条'}</button>
		{/if}
	</aside>
{/snippet}

<section aria-label={inPath?'路径回放':'我的知识星图'}>
	<div class="filters">
		<div class="lookup">
			<Icon name="search" size={16}/>
			<input type="search" placeholder="查找星图中的词条" aria-label="查找星图中的词条" bind:value={query}
				onkeydown={e=>{ if(e.key==='Escape') query=''; if(!e.isComposing && e.key==='Enter' && choices.length)pick(choices[0].id,true); }}/>
			{#if query}
				<div class="matches">
					{#each choices.slice(0,12) as choice}
						<button onclick={()=>pick(choice.id,true)}>{choice.title}</button>
					{:else}<p>当前视图中没有匹配词条。</p>{/each}
				</div>
			{/if}
		</div>
		<select aria-label="按领域筛选" bind:value={domain} onchange={reset}>
			<option value="">全部领域</option>
			{#each domains as id}<option value={id}>{domainName(id)}</option>{/each}
		</select>
		{#if !inPath}
			<select aria-label="按时间筛选" bind:value={days} onchange={reset}>
				<option value={0}>全部时间</option><option value={7}>近 7 天</option><option value={30}>近 30 天</option>
			</select>
		{/if}
		<select aria-label="显示连线" bind:value={layer} onchange={reset}>
			<option value="all">全部连线</option><option value="walk">已走路径</option><option value="knowledge">百科关联</option>
		</select>
	</div>
	<div class="stage">
		<div class="map">
			{#if layout.nodes.length}
				<SkyCanvas {sky} {layout} selected={current?.id} onpick={pick} bind:this={canvas}/>
				{#if session.prefs?.history_enabled && timeline.length>1}
					<div class="playback">
						<button class="text-link" onclick={play}>{playing?'Ⅱ 暂停':'▷ 回放'}</button>
						<input type="range" min="1" max={timeline.length} value={position} aria-label="探索时间轴"
							aria-valuetext={stamp(now)+' '+names(now.pageid)}
							oninput={e=>{playing=false; seek(e.currentTarget.valueAsNumber);}}/>
						<button class="text-link" onclick={()=>{playing=false;canvas?.reset();seek(timeline.length);}}>最新</button>
					</div>
					<div class="readout">
						<span>{stamp(now)} · {names(now.pageid)}</span>
						<span>{#if position<timeline.length}已点亮 {sky.nodes.length} 个词条 · {/if}{position} / {timeline.length}</span>
					</div>
				{/if}
				<p class="help">实线记录实际跳转，虚线表示当前查到的百科关联。回放按打开顺序点亮词条，收藏标记以现在为准。</p>
				<details bind:open={indexOpen}>
					<summary>词条索引 · {sky.nodes.length}</summary>
					{#if indexOpen}
					<div class="index">
						{#each choices.slice(0,indexLimit) as n}
							<button class="text-link" onclick={()=>pick(n.id,true)}>{n.title}</button>
						{/each}
						{#if choices.length>indexLimit}
							<button class="text-link" onclick={()=>indexLimit+=80}>显示更多 ↓</button>
						{/if}
					</div>
					{/if}
				</details>
			{:else}
				<div class="blank">这个范围还没有打开过的词条。<button class="text-link" onclick={()=>{domain='';days=0;reset();}}>重置筛选</button></div>
			{/if}
		</div>
		{#if current}{@render nodeInfo(current)}{/if}
	</div>
	{#if !inPath && atlas.bridges.length && !domain && layer==='all' && !days && cursor===total}
		<div class="bridge">
			<Icon name="sparkle" size={18}/>
			<span>最近连接不同区域的词条</span>
			{#each atlas.bridges.slice(-3).reverse() as b}
				<button class="text-link" onclick={()=>highlight(b.id)}>{names(b.id)} ↗</button>
			{/each}
		</div>
	{/if}
</section>

<style>
	section { margin-top:20px; }
	.filters,.lookup,.go,.type,.playback,.readout,.index,.bridge { display:flex; align-items:center; gap:10px; }
	.filters { flex-wrap:wrap; margin-bottom:14px; font-size:14px; }
	.lookup,select { background:var(--card); border:1px solid var(--border-strong); border-radius:12px; padding:8px 12px; min-height:42px; }
	.lookup { position:relative; flex:1 1 190px; }
	.lookup input { min-width:0; flex:1; }
	.matches { position:absolute; z-index:6; inset:calc(100% + 6px) 0 auto; max-height:235px; overflow:auto; background:var(--card); border-radius:12px; box-shadow:var(--shadow-float); padding:8px; }
	.matches button { display:block; padding:8px; width:100%; text-align:left; }
	.matches button:hover { background:var(--accent-soft); }
	.stage { display:grid; grid-template-columns:minmax(0,1fr) minmax(214px,26%); gap:clamp(18px,2.5vw,34px); }
	.map { min-width:0; }
	aside { font-size:14px; border-top:2px solid var(--accent); padding-top:14px; }
	.type { color:var(--secondary); font-weight:600; font-size:13px; }
	i { width:10px; height:10px; border-radius:50%; }
	h2 { font-weight:800; font-size:clamp(22px,2.5vw,29px); margin:10px 0; }
	h3 { font:700 15px var(--sans); padding-top:15px; border-top:1px solid var(--border-strong); }
	p,small,.readout,.help { color:var(--secondary); }
	small { display:block; font-size:12px; font-weight:450; }
	.go { flex-wrap:wrap; gap:14px; margin:16px 0; }
	.connection { display:block; width:100%; text-align:left; font-weight:700; color:var(--accent-deep); padding:10px 0; border-bottom:1px solid var(--border); }
	.moment,.bridge { background:var(--accent-soft); color:var(--accent-deep); border-radius:12px; padding:12px 14px; margin:18px 0; font-size:14px; }
	.moment :global(svg) { display:inline; margin-right:6px; vertical-align:middle; }
	.playback { margin:14px 0 4px; font-size:14px; }
	.playback input { min-width:0; flex:1; accent-color:var(--accent); cursor:pointer; }
	.readout { justify-content:space-between; font-variant-numeric:tabular-nums; font-size:13px; }
	.readout span:last-child { flex-shrink:0; }
	.help { font-size:13px; line-height:1.65; margin:10px 0; }
	.index,.bridge { flex-wrap:wrap; gap:10px 18px; }
	.index { font-size:14px; max-height:214px; overflow:auto; padding:8px; }
	summary { cursor:pointer; font-size:14px; font-weight:650; }
	.blank { padding:40px 0; }
	@media(max-width:1050px) {
		.stage { grid-template-columns:1fr; }
		aside { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:8px 14px; }
		aside > :not(header,.go) { grid-column:1/-1; }
		.go { flex-direction:column; align-self:center; margin:0; gap:6px; }
		.moment { margin:6px 0; }
	}
	@media(max-width:620px) {
		section { margin-top:12px; }
		aside header { scroll-margin-bottom:calc(86px + env(safe-area-inset-bottom)); }
		.lookup { flex-basis:100%; }
		.filters { gap:6px; }
		select { flex:1; min-width:0; padding:7px 4px; font-size:13px; }
		.go a { padding-inline:12px; }
	}
</style>
