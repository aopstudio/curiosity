<script lang="ts">
	let {
		name,
		size = 18,
		stroke = 1.6,
		class: klass = ''
	}: { name: string; size?: number; stroke?: number; class?: string } = $props();

	const icons: Record<string, string> = {
		discover:
			'<path d="M12 3l1.8 4.7L18.5 9.5 13.8 11.3 12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M18.5 15.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z"/>',
		explore:
			'<circle cx="5.5" cy="12" r="2.2"/><circle cx="18.5" cy="5.5" r="2.2"/><circle cx="18.5" cy="18.5" r="2.2"/><path d="M7.6 11.2l8.8-4.8M7.6 12.8l8.8 4.8"/>',
		sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M18.7 5.3l-1.6 1.6M6.9 17.1l-1.6 1.6"/>',
		map: '<path d="M3 6.5 9 4l6 2.5L21 4v13.5L15 20l-6-2.5L3 20zM9 4v13.5M15 6.5V20"/>',
		search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
		settings:
			'<path d="M4 7h9M17 7h3M4 12h3M11 12h9M4 17h11M19 17h1"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="17" r="2"/>',
		bookmark: '<path d="M6.5 4h11a1 1 0 0 1 1 1v15l-6.5-4.2L5.5 20V5a1 1 0 0 1 1-1z"/>',
		'bookmark-filled':
			'<path d="M6.5 4h11a1 1 0 0 1 1 1v15l-6.5-4.2L5.5 20V5a1 1 0 0 1 1-1z" fill="currentColor" stroke="none"/>',
		'arrow-right': '<path d="M4 12h15M13.5 6.5 19 12l-5.5 5.5"/>',
		'arrow-left': '<path d="M20 12H5M10.5 6.5 5 12l5.5 5.5"/>',
		'arrow-up-right': '<path d="M7 17 17 7M8 7h9v9"/>',
		shuffle:
			'<path d="M3 7h3.5c4.5 0 6.5 10 11 10H21M18 14l3 3-3 3M3 17h3.5c1.4 0 2.6-.9 3.6-2.1M14.4 8.9C15.1 7.7 16 7 17.5 7H21M18 4l3 3-3 3"/>',
		heart:
			'<path d="M12 20.5C5.5 16.5 3 13.2 3 9.8 3 7.1 5 5 7.7 5c1.6 0 3.1.8 4.3 2.4C13.2 5.8 14.7 5 16.3 5 19 5 21 7.1 21 9.8c0 3.4-2.5 6.7-9 10.7z"/>',
		'heart-filled':
			'<path d="M12 20.5C5.5 16.5 3 13.2 3 9.8 3 7.1 5 5 7.7 5c1.6 0 3.1.8 4.3 2.4C13.2 5.8 14.7 5 16.3 5 19 5 21 7.1 21 9.8c0 3.4-2.5 6.7-9 10.7z" fill="currentColor" stroke="none"/>',
		skip: '<path d="M20 11a8 8 0 0 0-14-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14 4.5L20 16M20 20v-4h-4"/>',
		external: '<path d="M13 5h6v6M19 5l-9 9M17 14v5H5V7h5"/>',
		menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
		close: '<path d="M6 6l12 12M18 6 6 18"/>',
		share:
			'<circle cx="6" cy="12" r="2.2"/><circle cx="17" cy="6" r="2.2"/><circle cx="17" cy="18" r="2.2"/><path d="M8 11l7-4M8 13l7 4"/>',
		check: '<path d="M4.5 12.5 9.5 17.5 20 7"/>',
		trash: '<path d="M4 7h16M9 7V4.5h6V7M6.5 7l1 13h9l1-13M10 11v5M14 11v5"/>',
		clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
		download: '<path d="M12 3v12M7 10.5l5 5 5-5M4 20h16"/>',
		user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4.2-6 8-6s7 2 8 6"/>',
		mail: '<rect x="3" y="5" width="18" height="14" rx="1.5"/><path d="M3.5 7 12 13l8.5-6"/>',
		lock: '<rect x="5" y="10" width="14" height="10" rx="1.5"/><path d="M8 10V7.5a4 4 0 0 1 8 0V10"/>',
		plus: '<path d="M12 5v14M5 12h14"/>',
		minus: '<path d="M5 12h14"/>',
		sparkle:
			'<path d="M12 3l1.7 4.5L18.2 9.2 13.7 10.9 12 15.4l-1.7-4.5L5.8 9.2l4.5-1.7zM19 15l.7 1.8L21.5 17.5l-1.8.7L19 20l-.7-1.8-1.8-.7 1.8-.7z"/>',
		info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.4"/>',
		eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
		calendar: '<rect x="3" y="5" width="18" height="16" rx="1.5"/><path d="M3 10h18M8 3v4M16 3v4"/>',
		flame:
			'<path d="M12 3c1 4 4 5 4 9a4 4 0 0 1-8 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-5 0-8z"/>',
		refresh: '<path d="M20 11a8 8 0 0 0-14-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14 4.5L20 16M20 20v-4h-4"/>',
		pin: '<path d="M12 21s6.5-5.6 6.5-11a6.5 6.5 0 1 0-13 0C5.5 15.4 12 21 12 21z"/><circle cx="12" cy="10" r="2.2"/>',
		compass: '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5 13.4 13.4 8.5 15.5 10.6 10.6z"/>',
		expand: '<path d="M8.5 3.5h-5v5M3.5 3.5 9 9M15.5 3.5h5v5M20.5 3.5 15 9M8.5 20.5h-5v-5M3.5 20.5 9 15M15.5 20.5h5v-5M20.5 20.5 15 15"/>',
		collapse: '<path d="M3.5 8.5h5v-5M8.5 8.5 3 3M20.5 8.5h-5v-5M15.5 8.5 21 3M3.5 15.5h5v5M8.5 15.5 3 21M20.5 15.5h-5v5M15.5 15.5 21 21"/>',
		hourglass: '<path d="M6 3h12M6 21h12M7 3c0 5 4 6 5 9-1 3-5 4-5 9M17 3c0 5-4 6-5 9 1 3 5 4 5 9"/>',
		atom: '<circle cx="12" cy="12" r="1.3" fill="currentColor" stroke="none"/><ellipse cx="12" cy="12" rx="9.5" ry="3.8"/><ellipse cx="12" cy="12" rx="9.5" ry="3.8" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="9.5" ry="3.8" transform="rotate(120 12 12)"/>',
		orbit:
			'<circle cx="12" cy="12" r="2.2"/><circle cx="12" cy="12" r="9.2" stroke-dasharray="1.6 3"/><ellipse cx="12" cy="12" rx="9.2" ry="4" transform="rotate(-30 12 12)"/><circle cx="19" cy="8" r="1.3" fill="currentColor" stroke="none"/>',
		gear: '<circle cx="12" cy="12" r="3.2"/><circle cx="12" cy="12" r="7.2" stroke-dasharray="2 2.2"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7"/>',
		quill:
			'<path d="M20 4c-7 0-11 4-12 9-1 2-2 4-4 6 1-5 2-8 4-11 2-3 6-4 12-4z"/><path d="M4 20 14 10"/>',
		palette:
			'<path d="M12 3a9 9 0 1 0 0 18c1.4 0 2-1 2-2 0-1.5-1-2-1-3.2 0-1 .8-1.8 1.8-1.8H17a4 4 0 0 0 4-4c0-4-4-7-9-7z"/><circle cx="8" cy="10" r="1" fill="currentColor" stroke="none"/><circle cx="12" cy="7" r="1" fill="currentColor" stroke="none"/><circle cx="16" cy="9" r="1" fill="currentColor" stroke="none"/><circle cx="8" cy="14" r="1" fill="currentColor" stroke="none"/>',
		laurel:
			'<path d="M12 21c-5-2-8-6-8-11 3 .5 5 2 6 4M12 21c5-2 8-6 8-11-3 .5-5 2-6 4"/><path d="M12 21V8"/><path d="M12 5l-2-2M12 5l2-2"/>',
		temple: '<path d="M3 9 12 4l9 5M4 9h16M5 9v9M9 9v9M15 9v9M19 9v9M4 21h16M3 18h18"/>',
		lyre: '<path d="M6 4c-1 6 0 10 3 13M18 4c1 6 0 10-3 13M6 7h12M8 7v10M10.5 7v11M13.5 7v11M16 7v10M7 18c2 1.5 8 1.5 10 0"/>',
		globe:
			'<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18M4.5 7.5h15M4.5 16.5h15"/>',
		book: '<path d="M12 6c-2-1.5-5-1.7-8-1v13c3-.7 6-.5 8 1 2-1.5 5-1.7 8-1V5c-3-.7-6-.5-8 1zM12 6v13"/>',
		dot: '<circle cx="12" cy="12" r="2" fill="currentColor" stroke="none"/>'
	};
</script>

<svg
	class="icon {klass}"
	width={size}
	height={size}
	viewBox="0 0 24 24"
	fill="none"
	stroke="currentColor"
	stroke-width={stroke}
	stroke-linecap="round"
	stroke-linejoin="round"
	aria-hidden="true"
	focusable="false"
>
	{@html icons[name] ?? icons.dot}
</svg>

<style>
	.icon {
		display: inline-block;
		flex: none;
		vertical-align: middle;
	}
</style>
