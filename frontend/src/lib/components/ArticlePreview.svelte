<script lang="ts">
	import WikiNotice from '$lib/components/WikiNotice.svelte';
	import type { Entry, Illustration, Saved } from '$lib/wiki';
	let { home=false, entry, onRead, onContinue, image, current, busy, legacy, change }: {
		home?: boolean;
		entry: Entry;
		onRead: () => void;
		onContinue?: (event: MouseEvent) => void;
		image: Illustration | null;
		current?: Saved;
		busy: boolean;
		legacy: boolean;
		change: (item: Entry, action: 'save' | 'favorite' | 'remove') => Promise<void>;
	} = $props();
	let expanded = $state(false);
	const lead = $derived(Array.from(entry.summary || ''));
</script>

<article id="entry-summary" tabindex="-1" class={{home}}>
	{#if image}
		<figure>
			<img src={image.url} alt={entry.title + '的百科配图'} referrerpolicy="no-referrer"
				onerror={e => { if (e.currentTarget.parentElement) e.currentTarget.parentElement.hidden = true; }} />
			<figcaption>
				<a href={image.source} target="_blank" rel="noreferrer">图片来源 ↗</a>{#if image.title} · {image.title}{/if} · {image.author} ·
				<a href={image.licenseUrl} target="_blank" rel="noreferrer">{image.license}</a>
			</figcaption>
		</figure>
	{/if}
	<h2>{entry.title}</h2>
	{#if entry.qid}<a class="text-link" href={'https://www.wikidata.org/wiki/' + entry.qid} target="_blank" rel="noreferrer">{entry.description ? entry.description + ' · ' : ''}Wikidata {entry.qid} ↗</a>{/if}
	<p class="summary">{home && !expanded && lead.length>170 ? lead.slice(0,170).join('')+'…' : entry.summary || '此页面没有可用导言，请前往维基百科查看。'}</p>
	{#if home && lead.length>170}
		<button class="text-link" aria-expanded={expanded} onclick={()=>expanded=!expanded}>{expanded?'收起摘要':'展开摘要'}</button>
	{/if}
	<div class="actions">
		{#if home}<a class="explore-link" href={'/explore?focus='+entry.pageid} onclick={onContinue}>继续探索 →</a>{/if}
		<a class={['btn',home?'btn--ghost':'btn--primary']} onclick={onRead} href={'https://zh.wikipedia.org/?curid=' + entry.pageid} target="_blank" rel="noreferrer">在维基百科阅读全文 ↗</a>
		{#if entry.summary && !legacy}
			<button class="btn btn--ghost" disabled={busy} onclick={() => change(entry, current ? 'remove' : 'save')}>{current ? '移出目录' : '加入目录'}</button>
			<button disabled={busy} onclick={() => change(entry, 'favorite')}>{current?.favorite ? '★ 取消特别喜欢' : '☆ 特别喜欢'}</button>
			{#if current && !entry.adapted && (entry.revision !== current.revision || current.adapted)}<button disabled={busy} onclick={() => change(entry, 'save')}>更新摘要</button>{/if}
		{/if}
	</div>
	<p class="small muted"><WikiNotice adapted={entry.adapted} />
		{#if entry.revision}<a href={'https://zh.wikipedia.org/w/index.php?oldid=' + entry.revision} target="_blank" rel="noreferrer">来源版本</a>{/if}
		{#if entry.description} · 描述来自 Wikidata（CC0）{/if}</p>
</article>

<style>
	.home { margin-top:0; }
	.home .summary { font-size:17px; line-height:1.85; }
	.explore-link { display:inline-flex; align-items:center; border-radius:13px; padding:10px 18px; background:var(--accent-deep); color:var(--card); font-size:15px; }
	.home .actions { gap:10px 12px; }
	.home .actions a.btn { order:3; border:0; padding:6px 0; box-shadow:none; background:none; color:var(--accent-deep); font-size:13px; }
	.home figure { float:none; width:100%; margin:0 0 16px; }
	.home img { max-height:240px; }

	figcaption { overflow-wrap: anywhere; }
	figure { float: right; width: min(38%,270px); margin: 0 0 12px 22px; }
	img { max-height: 230px; object-fit: contain; margin: auto; border-radius: 10px; }
	figcaption { font-size: 12px; color: var(--secondary); margin-top: 6px; }
	figcaption a, .small a { text-decoration: underline; text-underline-offset: 3px; }
	@media (max-width: 580px) {
		figure { float: none; width: 100%; margin: 0 0 14px; }
		img { max-height: 180px; }
	}
	h2 { font-weight: 800; font-size: clamp(24px, 3vw, 34px); line-height: 1.45; }
	article { background: var(--card); border: 2px solid var(--border); border-radius: 20px; padding: clamp(16px,3vw,26px); margin: 16px 0; }
	p { margin: 12px 0; color: var(--secondary); }
	.summary { white-space: pre-line; color: var(--ink); line-height: 2; font-size: 18px; }
	.actions { clear: both; display: flex; align-items: center; flex-wrap: wrap; gap: 10px 20px; margin-top: 16px; font-weight: 650; font-size: 14px; }
	a:hover, button:not(.btn):hover { text-decoration: underline; }
</style>
