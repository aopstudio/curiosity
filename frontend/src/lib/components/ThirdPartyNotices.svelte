<script lang="ts">
	import svelte from '../../../node_modules/svelte/LICENSE.md?raw';
	import kit from '../../../node_modules/@sveltejs/kit/LICENSE?raw';
	import capacitor from '../../../node_modules/@capacitor/core/LICENSE?raw';
	import capacitorApp from '../../../node_modules/@capacitor/app/LICENSE?raw';
	import android from '../../../node_modules/@capacitor/android/LICENSE?raw';
	import ios from '../../../node_modules/@capacitor/ios/LICENSE?raw';
	import cytoscape from '../../../node_modules/cytoscape/LICENSE?raw';
	import opencc from '../../../node_modules/opencc-js/LICENSE?raw';
	import dictionaries from '../../../node_modules/opencc-js/THIRD_PARTY_LICENSES.md?raw';
	import newsreader from '../../../node_modules/@fontsource-variable/newsreader/LICENSE?raw';
	import sans from '../../../node_modules/@fontsource-variable/noto-sans-sc/LICENSE?raw';
	import serif from '../../../node_modules/@fontsource-variable/noto-serif-sc/LICENSE?raw';
	const licenses = [
		['OpenCC JS',opencc+'\n'+dictionaries],
		['Svelte',svelte],['SvelteKit',kit],['Cytoscape.js',cytoscape],
		['Capacitor', [...new Set([capacitor,capacitorApp,android,ios])].join('\n')],
		['Newsreader',newsreader],['Noto Sans SC',sans],['Noto Serif SC',serif]
	];
</script>

<details>
	<summary>开源软件与字体许可</summary>
	{#each licenses as [title,body]}
		<details>
			<summary>{title}</summary>
			<pre>{body}</pre>
		</details>
	{/each}
</details>

<style>
	summary { font-weight:650; cursor:pointer; padding:10px 0; }
	details details { padding-inline-start:16px; }
	pre { white-space:pre-wrap; overflow-wrap:anywhere; font:13px/1.65 var(--sans); color:var(--secondary); }
</style>
