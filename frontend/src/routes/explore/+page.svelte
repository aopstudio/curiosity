<script lang="ts">
	import { page } from '$app/state';
	import Directory from '$lib/components/Directory.svelte';
	import ExploreAtlas from '$lib/components/ExploreAtlas.svelte';
</script>

{#key page.url.href}
	{#if page.url.searchParams.has('new') || page.url.searchParams.has('focus')}
		<Directory />
	{:else}
		<ExploreAtlas />
	{/if}
{/key}
