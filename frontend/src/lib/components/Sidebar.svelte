<script lang="ts">
	import { trail } from '$lib/trail.svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { deviceOnly, api, ApiError } from '$lib/api';
	import { random } from '$lib/wiki';
	import { session } from '$lib/session.svelte';
	import { toast } from '$lib/toast.svelte';
	import { firstChar } from '$lib/utils';

	import Icon from './Icon.svelte';
	import Wordmark from './Wordmark.svelte';

	let { ondismiss = undefined }: { ondismiss?: () => void } = $props();

	const mainNav = [
		{ href: '/', label: '发现', en: 'Discover', icon: 'discover' },
		{ href: '/explore', label: '探索', en: 'Explore', icon: 'explore' },
		{ href: '/for-you', label: '为你', en: 'For You', icon: 'sun' },
		{ href: '/journey', label: '我的目录', en: 'My Index', icon: 'map' }
	];

	let randomBusy = $state(false);

	function isActive(href: string): boolean {
		const path = page.url.pathname || '/';
		if (href === '/explore' && path.startsWith('/article/')) return true;
		return path === href || path.startsWith(href + '/');
	}

	async function randomWalk() {
		if (randomBusy) return;
		randomBusy = true;
		try {
			if (!(await api.get<{enabled: boolean}>('/api/directory').catch(err => {
				if (err instanceof ApiError && err.status === 404) return { enabled: true };
				throw err;
			})).enabled) throw new Error('当前站点已关闭联网检索。');
			const [article] = await random(new AbortController().signal, 1);
			if (!article) throw new Error('暂时没有随机结果，请重试。');
			trail.plan(article.pageid, 'random');
			ondismiss?.();
			await goto(`/article/${article.pageid}`);
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '暂时无法随机取页');
		} finally {
			randomBusy = false;
		}
	}
</script>

<div class="sidebar">
	<div>
		<Wordmark small />
		<p class="sidebar__tagline">从一个概念出发，探索整个知识世界</p>
	</div>

	<nav class="side-nav" aria-label="主要导航">
		{#each mainNav as item}
			<a
				href={item.href}
				class={['side-nav__item', { 'is-active': isActive(item.href) }]}
				aria-current={isActive(item.href) ? 'page' : undefined}
				onclick={ondismiss}
			>
				<span class="side-nav__icon"><Icon name={item.icon} size={19} stroke={1.5} /></span>
				<span class="side-nav__labels">
					<span class="side-nav__zh">{item.label}</span>
					<span class="side-nav__en">{item.en}</span>
				</span>
			</a>
		{/each}

		<div class="side-nav__group">漫游工具</div>
		<button class="side-nav__item side-nav__item--minor sidebar__random" onclick={randomWalk} disabled={randomBusy}>
			<span class="side-nav__icon"><Icon name="shuffle" size={17} stroke={1.5} /></span>
			<span class="side-nav__labels">
				<span class="side-nav__zh">{randomBusy ? '正在翻页…' : '随机一页'}</span>
			</span>
		</button>
		<a
			href="/search"
			class={['side-nav__item side-nav__item--minor', { 'is-active': isActive('/search') }]}
			onclick={ondismiss}
		>
			<span class="side-nav__icon"><Icon name="search" size={17} stroke={1.5} /></span>
			<span class="side-nav__labels"><span class="side-nav__zh">搜索</span></span>
		</a>
		<a
			href="/settings"
			class={['side-nav__item side-nav__item--minor', { 'is-active': isActive('/settings') }]}
			onclick={ondismiss}
		>
			<span class="side-nav__icon"><Icon name="settings" size={17} stroke={1.5} /></span>
			<span class="side-nav__labels"><span class="side-nav__zh">设置</span></span>
		</a>
	</nav>

	<div class="sidebar__spacer"></div>

	<p class="sidebar__quote">知识不是终点，<br />而是下一条路的入口。</p>

	<a class="sidebar__user" href="/settings" onclick={ondismiss}>
		<span class="avatar">{firstChar(session.user?.display_name)}</span>
		<span>
			{session.user?.display_name ?? '漫游者'}
			<br />
			<span class="small subtle">{deviceOnly ? '仅保存在本机' : session.user?.is_guest ? '访客账户' : session.user?.email ?? '已登录'}</span>
		</span>
	</a>
</div>

<style>
	.sidebar__random {
		width: 100%;
		text-align: left;
		font: inherit;
		background: transparent;
		border: 0;
		cursor: pointer;
	}
	.sidebar__random:disabled {
		opacity: 0.6;
		cursor: default;
	}
</style>
