<script lang="ts">
	import '../app.css';
	import { beforeNavigate } from '$app/navigation';
	import { clearDaily } from '$lib/daily';
	import { trail } from '$lib/trail.svelte';
	beforeNavigate(({ type }) => { trail.restoring = type === 'popstate'; });
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { Capacitor } from '@capacitor/core';
	import { App } from '@capacitor/app';
	import { deviceOnly, TOKEN_KEY, getToken } from '$lib/api';
	import { session } from '$lib/session.svelte';
	import { toast } from '$lib/toast.svelte';
	import Icon from '$lib/components/Icon.svelte';
	import Sidebar from '$lib/components/Sidebar.svelte';
	import Wordmark from '$lib/components/Wordmark.svelte';

	let { children } = $props();
	let drawerOpen = $state(false);
	let notified = false;

	const mobileNav = [
		{ href: '/', label: '发现', icon: 'discover' },
		{ href: '/explore', label: '探索', icon: 'explore' },
		{ href: '/for-you', label: '为你', icon: 'sun' },
		{ href: '/journey', label: '目录', icon: 'map' }
	];

	onMount(() => {
		void session.bootstrap();
		if (!deviceOnly && import.meta.env.PROD && 'serviceWorker' in navigator) {
			navigator.serviceWorker.register('/sw.js').catch(() => {
				/* installable PWA is a progressive enhancement */
			});
		}
		if (deviceOnly && Capacitor.getPlatform() === 'android') {
			const listener = App.addListener('backButton', ({ canGoBack }) => {
				const modal = document.querySelector<HTMLDialogElement>('dialog[open]');
				if (modal) {
					if (modal.dispatchEvent(new Event('cancel', {cancelable:true}))) modal.close();
				} else if (drawerOpen) {
					drawerOpen = false;
				} else {
					// Full-screen maps and other in-page dialogs dismiss on Escape.
					const overlay = document.querySelector<HTMLElement>('[role="dialog"][aria-modal="true"]');
					if (overlay) {
						overlay.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape',bubbles:true,cancelable:true}));
					} else if (canGoBack) {
						history.back();
					} else {
						void App.minimizeApp();
					}
				}
			});
			return () => { void listener.then(handle => handle.remove()); };
		}
	});

	$effect(() => {
		// re-apply the theme whenever the stored preference changes
		const theme = session.prefs?.theme;
		if (session.ready) session.applyTheme();
		if (!deviceOnly && session.ready && !notified) {
			notified = true;
			setTimeout(maybeNotify, 800);
		}
	});

	function mobileActive(href: string): boolean {
		const path = page.url.pathname || '/';
		if (href === '/explore' && path.startsWith('/article/')) return true;
		return path === href || path.startsWith(href + '/');
	}

	function maybeNotify() {
		try {
			if (typeof Notification === 'undefined') return;
			const pref = session.prefs;
			if (!pref?.daily_reminder || Notification.permission !== 'granted') return;
			const now = new Date();
			const [h, m] = pref.reminder_time.split(':').map(Number);
			if (now.getHours() * 60 + now.getMinutes() < h * 60 + m) return;
			const key = `${now.getFullYear()}-${now.getMonth() + 1}-${now.getDate()}`;
			if (localStorage.getItem('curiosity_reminded') === key) return;
			localStorage.setItem('curiosity_reminded', key);
			new Notification('今日的好奇心已备好', {
				body: '翻开 Curiosity，看看今天为你准备的知识概念。',
				icon: '/icons/icon-192.png'
			});
		} catch {
			/* notifications are best-effort */
		}
	}
</script>

<svelte:window
	onstorage={e => {
		if (e.storageArea !== localStorage) return;
		if (!e.key || (!deviceOnly && e.key === TOKEN_KEY && e.newValue !== getToken())) {
			session.ready = false;
			trail.clear();
			clearDaily();
			location.replace('/journey');
		} else if (e.key === 'curiosity_privacy_change') {
			trail.clear();
			clearDaily();
			location.replace('/journey');
		}
	}}
	onkeydown={(e) => {
		if (e.key === 'Escape' && drawerOpen) drawerOpen = false;
	}}
/>

{#if !session.ready}
	<div class="boot-screen">
		<div class="boot-inner">
			<Wordmark href="/" />
			{#if session.error}
				<p class="boot-error">{session.error}</p>
				<button class="btn btn--primary" onclick={() => session.bootstrap(true)}>再试一次</button>
			{:else}
				<p class="boot-text"><span class="boot-dot"></span>正在翻开今天的这一页…</p>
			{/if}
		</div>
	</div>
{:else}
	<div class="app-shell">
		<aside class="shell-sidebar">
			<Sidebar />
		</aside>

		<div class="shell-main">
			<header class="topbar">
				<Wordmark small />
				<div class="topbar__actions">
					<a class="icon-btn" href="/search" aria-label="搜索"><Icon name="search" size={19} /></a>
					<button class="icon-btn" onclick={() => (drawerOpen = true)} aria-label="打开导航菜单">
						<Icon name="menu" size={20} />
					</button>
				</div>
			</header>

			{#key session.user?.id}{@render children()}{/key}
		</div>

		<nav class="bottom-nav" aria-label="底部导航">
			{#each mobileNav as item}
				<a
					href={item.href}
					class={['bottom-nav__item', { 'is-active': mobileActive(item.href) }]}
					aria-current={mobileActive(item.href) ? 'page' : undefined}
				>
					<span class="bottom-nav__icon"><Icon name={item.icon} size={20} stroke={1.5} /></span>
					{item.label}
				</a>
			{/each}
		</nav>

		{#if drawerOpen}
			<div
				class="drawer-backdrop"
				role="presentation"
				onclick={e => { if (e.target === e.currentTarget) drawerOpen = false; }}
				onkeydown={e => { if (e.key === 'Escape') drawerOpen = false; }}
			>
				<div
					class="drawer"
					role="dialog"
					aria-modal="true"
					aria-label="导航"
					tabindex="-1"
				>
					<button class="icon-btn drawer__close" onclick={() => (drawerOpen = false)} aria-label="关闭导航">
						<Icon name="close" size={19} />
					</button>
					<Sidebar ondismiss={() => (drawerOpen = false)} />
				</div>
			</div>
		{/if}
	</div>
{/if}

<div class={['toast', { 'is-visible': toast.visible }]} role="status" aria-live="polite">{toast.message}</div>

<style>
	.boot-screen {
		min-height: 100vh;
		display: grid;
		place-items: center;
		padding: 24px;
	}
	.boot-inner {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 30px;
		text-align: center;
	}
	.boot-text {
		font-size: 13px;
		letter-spacing: 0.1em;
		color: var(--secondary);
		display: inline-flex;
		align-items: center;
		gap: 10px;
	}
	.boot-dot {
		width: 6px;
		height: 6px;
		border-radius: 50%;
		background: var(--accent);
		animation: pulse 1.2s ease-in-out infinite;
	}
	.boot-error {
		color: var(--danger);
		font-size: 14px;
		max-width: 420px;
	}
	@keyframes pulse {
		0%,
		100% {
			opacity: 0.3;
			transform: scale(0.85);
		}
		50% {
			opacity: 1;
			transform: scale(1.1);
		}
	}
</style>
