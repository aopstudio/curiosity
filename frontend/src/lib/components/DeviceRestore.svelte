<script lang="ts">
	import { tick } from 'svelte';
	import { goto } from '$app/navigation';
	import { api } from '$lib/api';
	import { backupLimit, decodeBackup } from '$lib/backup';
	import { session } from '$lib/session.svelte';
	import { toast } from '$lib/toast.svelte';
	import Icon from './Icon.svelte';

	let { busy = $bindable(false) }: { busy:boolean } = $props();
	type Counts = {saved:number; visits:number};
	type Preview = {
		name:string;
		file:unknown;
		current:Counts & {revision:string};
		incoming:Counts;
	};
	let picker: HTMLInputElement;
	let dialog: HTMLDialogElement;
	let preview = $state.raw<Preview | null>(null);
	let enableHistory = $state(false);
	let problem = $state('');

	async function inspect() {
		const file = picker.files?.[0];
		picker.value = '';
		if (!file || busy) return;
		problem = '';
		busy = true;
		try {
			if (file.size > backupLimit) throw new Error('此文件超过 32 MB，暂时无法在本机恢复。');
			const input:unknown = JSON.parse((await file.text()).replace(/^\uFEFF/,''));
			const library = decodeBackup(input,session.taxonomy?.domains.map(d=>d.id) ?? []);
			const current = await api.get<Preview['current']>('/api/device/summary');
			enableHistory = false;
			preview = {name:file.name, file:input, current,
				incoming:{saved:library.saved.length,visits:library.visits.length}};
			await tick();
			dialog.showModal();
		} catch (error) {
			preview = null;
			problem = error instanceof SyntaxError ? '无法读取备份，请选择完整的 JSON 文件。'
				: error instanceof Error ? error.message : '备份读取失败，本机数据未更改。';
		} finally { busy = false; }
	}

	async function restore() {
		if (busy || !preview) return;
		busy = true;
		try {
			const result = await api.post<Counts>('/api/device/restore',{
				file:preview.file,revision:preview.current.revision,enableHistory
			});
			dialog.close();
			session.resetReading();
			await session.logout();
			await goto('/journey',{replaceState:true});
			toast.show('已恢复 ' + result.saved + ' 篇收藏和 ' + result.visits + ' 条探索记录。',4000);
		} catch (error) {
			dialog.close();
			problem = error instanceof Error ? error.message : '未能恢复，请重新选择备份。';
		} finally { busy = false; }
	}
</script>

<input type="file" hidden bind:this={picker} accept=".json,application/json" onchange={inspect} />
<button class="btn btn--ghost" disabled={busy} onclick={() => picker.click()}>
	<Icon name="refresh" size={15} /> 从备份恢复
</button>
{#if problem}<p class="status-banner status-banner--error" role="alert">{problem}</p>{/if}

<dialog bind:this={dialog} aria-labelledby="restore-heading" oncancel={e=>{if (busy) e.preventDefault();}}
	onclose={() => preview=null}>
	{#if preview}
		<h2 id="restore-heading">恢复本机备份</h2>
		<p class="filename">{preview.name}</p>
		<table>
			<thead><tr><th scope="col">内容</th><th scope="col">本机现有</th><th scope="col">恢复后</th></tr></thead>
			<tbody>
				<tr><th scope="row">收藏</th><td>{preview.current.saved} 篇</td><td>{preview.incoming.saved} 篇</td></tr>
				<tr><th scope="row">探索记录</th><td>{preview.current.visits} 条</td><td>{preview.incoming.visits} 条</td></tr>
			</tbody>
		</table>
		<p>备份将替换本机的收藏、探索历史、偏好和推荐反馈。请先导出需要保留的数据。</p>
		<label><input type="checkbox" class="check" bind:checked={enableHistory} disabled={busy} /> 恢复后开启探索历史</label>
		<p class="small muted">不勾选时，恢复的历史会保留并隐藏，不参与推荐。今日推荐会重新生成。</p>
		<div class="form-actions">
			<button class="btn btn--ghost" disabled={busy} onclick={() => dialog.close()}>取消恢复</button>
			<button class="btn btn--danger" disabled={busy} onclick={restore}>{busy?'正在恢复…':'确认替换'}</button>
		</div>
	{/if}
</dialog>

<style>
	dialog { margin:auto; padding:clamp(18px,5vw,30px); background:var(--card); color:var(--ink); width:min(442px,92vw);
		max-height:calc(94dvh - env(safe-area-inset-top) - env(safe-area-inset-bottom)); overflow:auto;
		border:1px solid var(--border-strong); border-radius:20px; box-shadow:var(--shadow-float); font-size:15px; }
	dialog::backdrop { background:rgba(20,36,47,0.48); }
	h2 { font-size:23px; font-weight:800; }
	.filename { color:var(--secondary); font-size:13px; overflow-wrap:anywhere; }
	table { width:100%; margin:16px 0; font-size:14px; font-variant-numeric:tabular-nums; }
	td,th { text-align:right; padding:7px 0; border-bottom:1px solid var(--border); white-space:nowrap; }
	th { color:var(--secondary); font-weight:500; }
	th:first-child { text-align:left; }
	td:last-child, thead th:last-child { font-weight:750; color:var(--accent-deep); }
	label { display:flex; align-items:center; gap:10px; min-height:44px; margin-top:8px; font-weight:650; }
	.form-actions { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
	.btn { min-height:44px; padding-inline:12px; }
</style>
