<script lang="ts">
	let { href = '/', small = false }: { href?: string; small?: boolean } = $props();
</script>

<a class="wordmark" {href} aria-label="Curiosity 首页">
	<img class="wordmark__mark" src="/sprout.svg" alt="" />
	<span class="wordmark__text">
		<span class="wordmark__name">Curiosity</span>
		{#if !small}<span class="wordmark__sub">好奇心研究所</span>{/if}
	</span>
</a>
