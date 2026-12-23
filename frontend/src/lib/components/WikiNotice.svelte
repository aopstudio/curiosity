<script lang="ts">
	let { kind = '导言', adapted=false }: { kind?: string; adapted?: boolean } = $props();
</script>

<span class="small muted">维基百科贡献者 · {adapted ? '离线选读，已改写' : kind + '节选，已转为纯文本'} · <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noreferrer">CC BY-SA 4.0</a></span>
