<script lang="ts">
	import { page } from '$app/state';
	import Directory from '$lib/components/Directory.svelte';
</script>

{#key page.url.href}
	<Directory />
{/key}
