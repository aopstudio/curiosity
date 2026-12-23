<script lang="ts">
	import { deviceOnly } from "$lib/api";
	import DeviceRestore from '$lib/components/DeviceRestore.svelte';
	import ThirdPartyNotices from '$lib/components/ThirdPartyNotices.svelte';
	import InterestSources from '$lib/components/InterestSources.svelte';
	import { onMount, tick } from 'svelte';
	import { goto } from '$app/navigation';
	import { api, setToken } from '$lib/api';
	import { session } from '$lib/session.svelte';
	import { toast } from '$lib/toast.svelte';
	import type { Preferences, DirectoryProfile, UserPublic } from '$lib/types';
	import { pct } from '$lib/utils';
	import Icon from '$lib/components/Icon.svelte';

	let profile = $state<DirectoryProfile | null>(null);
	let profileLoading = $state(true);
	let manual = $state<Record<string, number>>({});
	let excluded = $state<string[]>([]);
	let seeds = $state<string[]>([]);
	let profileBusy = $state(false);

	let dailyCount = $state(6);
	let interestPct = $state(50);
	let crossPct = $state(30);
	let prefsBusy = $state(false);
	let themeBusy = $state(false);

	const randomPct = $derived(Math.max(0, 100 - interestPct - crossPct));
	const interestMax = $derived(Math.max(0, 90 - crossPct));
	const crossMax = $derived(Math.max(0, 90 - interestPct));

	let reminder = $state(false);
	let reminderTime = $state('09:00');
	let weeklyDigest = $state(true);
	let notifBusy = $state(false);
	let notifPermission = $state('default');

	let nameInput = $state('');
	let nameBusy = $state(false);
	let email = $state('');
	let password = $state('');
	let authBusy = $state(false);
	let authError = $state('');
	let loginMode = $state(false);
	let loginEmail = $state('');
	let loginPassword = $state('');
	let dataBusy = $state(false);

	const themes: { value: Preferences['theme']; label: string }[] = [
		{ value: 'auto', label: '跟随系统' },
		{ value: 'light', label: '浅色纸张' },
		{ value: 'dark', label: '深色夜间' }
	];

	function applyProfile(p: DirectoryProfile) {
		profile = p;
		const next: Record<string, number> = {};
		for (const d of session.taxonomy?.domains ?? []) {
			next[d.id] = Math.round((p.profile.find((x) => x.domain === d.id)?.manual ?? 0.5) * 100);
			if (!(d.id in next)) next[d.id] = 50;
		}
		manual = next;
		excluded = [...p.excluded_domains];
		seeds = [...p.seed_domains];
	}

	function applyPrefs(p: Preferences) {
		dailyCount = p.daily_count;
		interestPct = Math.round(p.interest_ratio * 100);
		crossPct = Math.round(p.cross_domain_ratio * 100);
		reminder = p.daily_reminder;
		reminderTime = p.reminder_time;
		weeklyDigest = p.weekly_digest;
	}

	async function refreshProfile() {
		applyProfile(await api.get<DirectoryProfile>('/api/directory/interest'));
	}

	onMount(async () => {
		const anchor = location.hash.slice(1);
		if (session.prefs) applyPrefs(session.prefs);
		nameInput = session.user?.display_name ?? '';
		if (typeof Notification !== 'undefined') notifPermission = Notification.permission;
		else notifPermission = 'unsupported';
		profileLoading = true;
		try {
			await refreshProfile();
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '加载兴趣画像失败');
		} finally {
			profileLoading = false;
			// The asynchronously populated profile changes the height above each deep link.
			if (anchor) {
				await tick();
				const target = document.getElementById(anchor);
				if (location.hash.slice(1) === anchor && target?.classList.contains('settings-section'))
					target.scrollIntoView({ block:'start', behavior:'instant' });
			}
		}
	});

	function toggleExcluded(domainId: string) {
		if (excluded.includes(domainId)) excluded = excluded.filter((d) => d !== domainId);
		else excluded = [...excluded, domainId];
	}

	function toggleSeed(domainId: string) {
		if (seeds.includes(domainId)) seeds = seeds.filter((d) => d !== domainId);
		else if (seeds.length < 4) seeds = [...seeds, domainId];
		else toast.show('起步兴趣最多选择 4 个领域');
	}

	async function saveProfile() {
		if (profileBusy || !session.taxonomy) return;
		profileBusy = true;
		try {
			const weights: Record<string, number> = {};
			for (const d of session.taxonomy.domains) {
				weights[d.id] = (manual[d.id] ?? 50) / 100;
			}
			await session.saveProfile({
				manual_weights: weights,
				excluded_domains: excluded,
				seed_domains: seeds
			});
			await refreshProfile();
			toast.show('兴趣画像已更新，今天的推荐会重新安排');
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '保存失败，请重试');
		} finally {
			profileBusy = false;
		}
	}

	async function resetProfile() {
		if (profileBusy || !session.taxonomy) return;
		profileBusy = true;
		try {
			const weights: Record<string, number> = {};
			for (const d of session.taxonomy.domains) weights[d.id] = 0.5;
			await session.saveProfile({
				manual_weights: weights,
				excluded_domains: []
			});
			await refreshProfile();
			toast.show('已恢复为系统根据行为判断的画像');
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '重置失败，请重试');
		} finally {
			profileBusy = false;
		}
	}

	async function savePrefs() {
		if (prefsBusy) return;
		prefsBusy = true;
		try {
			await session.savePreferences({
				daily_count: dailyCount,
				interest_ratio: interestPct / 100,
				cross_domain_ratio: crossPct / 100,
				random_ratio: randomPct / 100
			});
			toast.show('推荐偏好已保存，今日推荐已重新安排');
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '保存失败，请重试');
		} finally {
			prefsBusy = false;
		}
	}

	function resetPrefs() {
		dailyCount = deviceOnly ? 10 : 6;
		interestPct = 50;
		crossPct = 30;
	}

	async function chooseTheme(theme: Preferences['theme']) {
		if (themeBusy || session.prefs?.theme === theme) return;
		themeBusy = true;
		try {
			await session.savePreferences({ theme });
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '主题切换失败');
		} finally {
			themeBusy = false;
		}
	}

	async function requestNotifications() {
		if (!('Notification' in window)) {
			toast.show('当前浏览器不支持桌面通知');
			return;
		}
		try {
			const permission = await Notification.requestPermission();
			notifPermission = permission;
			toast.show(permission === 'granted' ? '浏览器通知已允许' : '没有获得通知权限');
		} catch {
			toast.show('请求通知权限失败');
		}
	}

	async function saveNotifications() {
		if (notifBusy) return;
		notifBusy = true;
		try {
			await session.savePreferences({
				daily_reminder: reminder,
				reminder_time: reminderTime,
				weekly_digest: weeklyDigest
			});
			toast.show(deviceOnly ? '简报设置已保存' : '通知设置已保存');
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '保存失败，请重试');
		} finally {
			notifBusy = false;
		}
	}

	async function saveName() {
		const name = nameInput.trim();
		if (!name || nameBusy) return;
		nameBusy = true;
		try {
			const user = await api.patch<UserPublic>('/api/auth/me', { display_name: name });
			session.user = { ...(session.user as UserPublic), ...user };
			toast.show('名字已更新');
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '保存失败');
		} finally {
			nameBusy = false;
		}
	}

	async function bindEmail() {
		authError = '';
		if (!email.trim() || password.length < 8) {
			authError = '请输入有效邮箱，密码至少 8 位';
			return;
		}
		authBusy = true;
		try {
			const res = await api.post<{ token: string; user: UserPublic }>('/api/auth/register', {
				email: email.trim(),
				password,
				display_name: nameInput.trim() || undefined
			});
			setToken(res.token);
			session.user = res.user;
			await session.refreshUser();
			password = '';
			toast.show('邮箱已绑定，旅程数据已保留');
		} catch (err) {
			authError = err instanceof Error ? err.message : '绑定失败';
		} finally {
			authBusy = false;
		}
	}

	async function doLogin() {
		authError = '';
		if (!loginEmail.trim() || !loginPassword) {
			authError = '请输入邮箱与密码';
			return;
		}
		authBusy = true;
		try {
			await session.login(loginEmail.trim(), loginPassword);
			toast.show('已登录，正在打开你的旅程');
			setTimeout(() => goto('/journey'), 500);
		} catch (err) {
			authError = err instanceof Error ? err.message : '登录失败';
		} finally {
			authBusy = false;
		}
	}

	async function logout() {
		await session.logout();
		await goto('/journey');
	}

	async function exportData() {
		if (dataBusy) return;
		dataBusy = true;
		try {
			const result = await api.download('/api/auth/export', 'curiosity-data.json');
			if (result !== 'cancelled') toast.show(result === 'saved' ? '备份文件已保存' : '已开始下载，请在下载列表中查看。');
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '导出失败');
		} finally {
			dataBusy = false;
		}
	}

	async function toggleSync() {
		if (dataBusy) return;
		dataBusy = true;
		try {
			const prefs = await session.savePreferences({retain_daily: !session.prefs?.retain_daily});
			session.resetDaily();
			toast.show(prefs.retain_daily ? '下次打开推荐时保留当天顺序' : '已删除今日推荐顺序');
		} catch (err) { toast.show(err instanceof Error ? err.message : '设置未保存'); }
		finally { dataBusy = false; }
	}

	async function toggleHistory() {
		if (dataBusy) return;
		dataBusy = true;
		try {
			const prefs = await session.savePreferences({ history_enabled: !session.prefs?.history_enabled });
			session.resetReading();
			profile = null;
			await refreshProfile();
			toast.show(prefs.history_enabled ? '已开启探索历史' : '已停止记录。旧记录可单独清除。');
		} catch (err) { toast.show(err instanceof Error ? err.message : '设置未保存'); }
		finally { dataBusy = false; }
	}

	async function clearActivity() {
		if (dataBusy || !confirm('清除全部探索历史和本次路径？收藏和偏好会保留。')) return;
		dataBusy = true;
		try {
			const result = await api.del<{removed: number; history_version: number}>('/api/activity');
			if (session.prefs) session.prefs.history_version = result.history_version;
			session.resetReading();
			profile = null;
			await refreshProfile();
			toast.show('已清除 ' + result.removed + ' 条探索记录');
		} catch (err) { toast.show(err instanceof Error ? err.message : '清除失败'); }
		finally { dataBusy = false; }
	}

	async function clearHistory() {
		if (dataBusy) return;
		if (!confirm('仅清除旧版浏览记录与阅读事件？新版探索历史和收藏会保留。')) return;
		dataBusy = true;
		try {
			const res = await api.del<{ removed: number }>('/api/journey/history');
			toast.show(`已清除 ${res.removed} 条浏览记录`);
			await session.refreshUser();
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '清除失败');
		} finally {
			dataBusy = false;
		}
	}

	async function deleteAccount() {
		if (dataBusy) return;
		if (!confirm('这会删除全部收藏、浏览记录与兴趣画像，且无法恢复。确定继续吗？')) return;
		dataBusy = true;
		try {
			await api.del('/api/auth/me');
			session.resetReading();
			await session.logout();
			toast.show('数据已删除');
			await goto('/');
		} catch (err) {
			toast.show(err instanceof Error ? err.message : '删除失败');
			dataBusy = false;
		}
	}
</script>

<svelte:head>
	<title>设置 · Curiosity</title>
</svelte:head>

<div class="page">
	<main class="main-col">
		<header class="page-head">
			<div class="date-line">设置 · Settings</div>
			<h1 class="page-title">{deviceOnly ? '偏好与本机数据' : '偏好与账户'}</h1>
			<p class="page-lead">
				Curiosity 的兴趣画像是可解释、可修改的。你可以看到系统如何理解你，也可以随时把它调回自己更喜欢的样子。
			</p>
		</header>

		<section class="settings-section" id="profile">
			<h2 class="settings-title">兴趣画像</h2>
			<p class="settings-desc">
				手动选择、收藏与自愿保存的探索记录共同决定推荐起点。这里显示当前分数，搜索原文不会写入探索历史。
			</p>

			{#if profileLoading}
				<div class="loading-block">正在读取你的兴趣画像…</div>
			{:else if profile}
				<InterestSources {profile} refresh={refreshProfile} />
				<div>
					{#each profile.profile as item (item.domain)}
						<div class={['profile-row', { 'is-excluded': excluded.includes(item.domain) }]}>
							<div class="profile-row__name">
								{item.name}
								<small>{item.name_en}</small>
							</div>
							<div class="profile-row__slider">
								<input
									type="range"
									class="slider"
									min="0"
									max="100"
									step="1"
									bind:value={manual[item.domain]}
									aria-label={`${item.name} 兴趣权重`}
								/>
								<span class="small muted" style="width:36px;text-align:right">
									{manual[item.domain] ?? 50}
								</span>
							</div>
							<div class="profile-row__share">{pct(item.share)}</div>
							<div class="profile-row__bottom">
								<span>
									{item.is_seed ? '起步兴趣' : item.event_count > 0 ? `来自 ${item.event_count} 个词条` : '尚无互动'}
								</span>
								<label style="display:inline-flex;align-items:center;gap:6px;margin-left:auto;cursor:pointer">
									<input
										type="checkbox"
										class="check"
										checked={excluded.includes(item.domain)}
										onchange={() => toggleExcluded(item.domain)}
									/> 排除这个领域
								</label>
							</div>
						</div>
					{/each}
				</div>

				<div style="margin-top:22px">
					<div class="field__label" style="margin-bottom:8px">起步兴趣（最多 4 个，会作为持续的弱权重）</div>
					<div class="chip-row">
						{#each session.taxonomy?.domains ?? [] as domain}
							<button
								class={['chip chip--sm', { 'is-on': seeds.includes(domain.id) }]}
								onclick={() => toggleSeed(domain.id)}
								aria-pressed={seeds.includes(domain.id)}
							>
								{domain.name}
							</button>
						{/each}
					</div>
				</div>

				<div class="form-actions">
					<button class="btn btn--primary" onclick={saveProfile} disabled={profileBusy}>
						{profileBusy ? '正在保存…' : '保存兴趣画像'}
					</button>
					<button class="btn btn--ghost" onclick={resetProfile} disabled={profileBusy}>恢复系统判断</button>
				</div>
				<p class="small muted" style="margin-top:10px">
					右侧百分比是已保存的各领域权重占比，另有未分类词条。手动调整后点击「保存」会立即重新计算，并重新安排今天的推荐。
				</p>
			{/if}
		</section>

		<section class="settings-section" id="preferences">
			<h2 class="settings-title">推荐偏好</h2>
			<p class="settings-desc">
				同一天首次打开时，按比例混合兴趣延伸、跨领域和随机发现。缺少可靠关联时，其他来源会补位。
			</p>

			<div class="ratio-row" style="grid-template-columns:110px 1fr 64px">
				<label for="daily-count">每日推荐上限</label>
				<input
					id="daily-count"
					type="range"
					class="slider"
					min="3"
					max="12"
					step="1"
					bind:value={dailyCount}
				/>
				<span class="num">{dailyCount} 篇</span>
			</div>
			<div class="ratio-row" style="grid-template-columns:110px 1fr 64px">
				<label for="ratio-interest">兴趣延伸</label>
				<input
					id="ratio-interest"
					type="range"
					class="slider"
					min="0"
					max={interestMax}
					step="1"
					bind:value={interestPct}
				/>
				<span class="num">{interestPct}%</span>
			</div>
			<div class="ratio-row" style="grid-template-columns:110px 1fr 64px">
				<label for="ratio-cross">跨领域</label>
				<input
					id="ratio-cross"
					type="range"
					class="slider"
					min="0"
					max={crossMax}
					step="1"
					bind:value={crossPct}
				/>
				<span class="num">{crossPct}%</span>
			</div>
			<div class="ratio-row" style="grid-template-columns:110px 1fr 64px">
				<span>随机发现</span>
				<div class="domain-bar__track" style="height:3px">
					<div class="domain-bar__fill" style="width:{randomPct}%;background:var(--accent)"></div>
				</div>
				<span class="num">{randomPct}%</span>
			</div>
			<p class="small muted">随机发现至少保留 10%。三项相加恒为 100%。</p>

			<div class="form-actions">
				<button class="btn btn--primary" onclick={savePrefs} disabled={prefsBusy}>
					{prefsBusy ? '正在保存…' : '保存推荐偏好'}
				</button>
				<button class="btn btn--quiet" onclick={resetPrefs}>重置为默认</button>
			</div>
			<div class="toggle-row">
				<div>
					<div class="toggle-row__label">{deviceOnly ? '保留今日推荐顺序' : '跨设备同步今日推荐'}</div>
					<div class="toggle-row__hint">{#if deviceOnly}开启后在本机保留当天的推荐编号和顺序，次日失效。{:else}默认仅当前标签页暂存当日顺序。开启后本站为账户保留当天推荐的页面编号、顺序与来源代码，次日失效。关闭会删除服务器副本。主动选择的喜欢、减少与隐藏会作为个人偏好保留。{/if}</div>
				</div>
				<button class={['switch', { 'is-on': session.prefs?.retain_daily }]} role="switch"
					aria-label={deviceOnly ? '保留今日推荐顺序' : '跨设备同步今日推荐'} aria-checked={!!session.prefs?.retain_daily}
					disabled={dataBusy} onclick={toggleSync}></button>
			</div>
		</section>

		<section class="settings-section" id="appearance">
			<h2 class="settings-title">外观</h2>
			<p class="settings-desc">纸张、墨色与衬线字体的阅读空间。选择会立即生效，并自动保存。</p>
			<div class="theme-options">
				{#each themes as opt}
					<button
						class={['theme-option', { 'is-on': session.prefs?.theme === opt.value }]}
						onclick={() => chooseTheme(opt.value)}
						disabled={themeBusy}
						aria-pressed={session.prefs?.theme === opt.value}
					>
						{opt.label}
					</button>
				{/each}
			</div>
		</section>

		<section class="settings-section" id="notifications">
			{#if deviceOnly}
			<h2 class="settings-title">每周简报</h2>
			{:else}
			<h2 class="settings-title">通知设置</h2>
			<p class="settings-desc">
				Curiosity 不会频繁打扰你。开启后，你可以在设定的时间收到一条「今天的好奇心已备好」的浏览器通知。提醒只在浏览器打开本站时触发，不依赖后台常驻运行。
			</p>
			<div class="toggle-row">
				<div>
					<div class="toggle-row__label">每日知识提醒</div>
					<div class="toggle-row__hint">在每天设定的时间，提醒你翻开今天的一页。</div>
				</div>
				<button
					class={['switch', { 'is-on': reminder }]}
					role="switch"
					aria-checked={reminder}
					aria-label="每日知识提醒"
					onclick={() => (reminder = !reminder)}
				></button>
			</div>
			<div class="field" style="max-width:220px;margin-top:16px">
				<label for="reminder-time">提醒时间</label>
				<input id="reminder-time" class="input" type="time" bind:value={reminderTime} />
			</div>
			{/if}
			<div class="toggle-row" style="margin-top:10px">
				<div>
					<div class="toggle-row__label">每周发现</div>
					<div class="toggle-row__hint">在「为你」页底部保留你的每周知识简报。</div>
				</div>
				<button
					class={['switch', { 'is-on': weeklyDigest }]}
					role="switch"
					aria-checked={weeklyDigest}
					aria-label="每周发现"
					onclick={() => (weeklyDigest = !weeklyDigest)}
				></button>
			</div>
			<div class="form-actions">
				<button class="btn btn--primary" onclick={saveNotifications} disabled={notifBusy}>
					{notifBusy ? '正在保存…' : deviceOnly ? '保存简报设置' : '保存通知设置'}
				</button>
				{#if !deviceOnly}
				{#if notifPermission === 'granted'}
					<span class="small muted">浏览器通知已允许</span>
				{:else if notifPermission === 'denied'}
					<span class="small muted">浏览器已拒绝通知，可在站点权限中重新开启</span>
				{:else if notifPermission === 'unsupported'}
					<span class="small muted">当前浏览器不支持通知</span>
				{:else}
					<button class="btn btn--ghost" onclick={requestNotifications}>允许浏览器通知</button>
				{/if}
				{/if}
			</div>
		</section>

		{#if !deviceOnly}
		<section class="settings-section" id="account">
			<h2 class="settings-title">账户</h2>
			{#if session.user}
				<div class="form-row">
					<div class="field">
						<label for="display-name">显示名字</label>
						<input id="display-name" class="input" bind:value={nameInput} maxlength="40" />
					</div>
					<div class="field">
						<span class="field__label">账户类型</span>
						<div class="input" style="display:flex;align-items:center;gap:8px;background:var(--paper-deep)">
							<Icon name={session.user.is_guest ? 'user' : 'mail'} size={15} />
							{session.user.is_guest ? '访客账户 · 本浏览器登录' : session.user.email}
						</div>
					</div>
				</div>
				<div class="form-actions">
					<button class="btn btn--ghost btn--sm" onclick={saveName} disabled={nameBusy}>
						{nameBusy ? '保存中…' : '保存名字'}
					</button>
					{#if !session.user.is_guest}
						<button class="btn btn--ghost btn--sm" onclick={logout}>退出登录</button>
					{/if}
				</div>

				{#if session.user.is_guest}
					<div class="status-banner" style="margin-top:22px">
						你正在以访客身份漫游，收藏与已开启的历史保存在本站匿名账户里，登录凭证保存在此浏览器。绑定邮箱后，可以在其他设备登录并保留现在的旅程。
					</div>
					<div class="form-row" style="margin-top:18px">
						<div class="field">
							<label for="bind-email">邮箱</label>
							<input id="bind-email" class="input" type="email" autocomplete="email" bind:value={email} placeholder="you@example.com" />
						</div>
						<div class="field">
							<label for="bind-password">设置密码（至少 8 位）</label>
							<input id="bind-password" class="input" type="password" autocomplete="new-password" bind:value={password} placeholder="••••••••" />
						</div>
					</div>
					<div class="form-actions">
						<button class="btn btn--primary" onclick={bindEmail} disabled={authBusy}>
							{authBusy ? '正在绑定…' : '绑定邮箱，保存旅程'}
						</button>
						<button class="btn btn--quiet btn--sm" onclick={() => (loginMode = !loginMode)}>
							{loginMode ? '收起登录' : '已有账户？登录'}
						</button>
					</div>
				{/if}

				{#if loginMode}
					<div class="status-banner" style="margin-top:18px">登录另一个账户会切换到它的收藏、历史与兴趣画像。</div>
					<div class="form-row" style="margin-top:16px">
						<div class="field">
							<label for="login-email">登录邮箱</label>
							<input id="login-email" class="input" type="email" autocomplete="email" bind:value={loginEmail} />
						</div>
						<div class="field">
							<label for="login-password">登录密码</label>
							<input id="login-password" class="input" type="password" autocomplete="current-password" bind:value={loginPassword} />
						</div>
					</div>
					<div class="form-actions">
						<button class="btn btn--primary" onclick={doLogin} disabled={authBusy}>
							{authBusy ? '正在登录…' : '登录'}
						</button>
					</div>
				{/if}
				{#if authError}<p class="status-banner status-banner--error">{authError}</p>{/if}
				{#if !session.user.is_guest}
					<p class="small muted" style="margin-top:18px">
						你在 {session.user.email} 下的阅读、收藏与画像会跟随账户保存。要切换账户，请先退出登录。
					</p>
				{/if}
			{/if}
		</section>

		{/if}
		<section class="settings-section" id="data">
			<h2 class="settings-title">数据与隐私</h2>
			<p class="settings-desc">
				设备直接访问维基百科、Wikidata 与维基共享资源，获取词条、图片和推荐。它们能看到相关页面编号或关键词。{deviceOnly ? '数据只存在本机，卸载或清理应用数据可能导致丢失。' : '本站可导出账户数据，包含暂时停用的历史。'}
			</p>
			<div class="toggle-row">
				<div>
					<div class="toggle-row__label">保存探索历史</div>
					<div class="toggle-row__hint">开启后保存打开摘要、点击原文的时间、来源、页面和实体编号、领域及访问之间的路径，用于知识星图、回顾和推荐。历史不保存搜索原文或正文。星图会按页面编号向维基百科查询名称和关联。</div>
				</div>
				<button class={['switch', { 'is-on': session.prefs?.history_enabled }]} role="switch"
					aria-label="保存探索历史" aria-checked={!!session.prefs?.history_enabled}
					disabled={dataBusy} onclick={toggleHistory}></button>
			</div>
			<p class="settings-desc">
				关闭后仅在内存中显示当前路径，旧历史保留但不展示、不参与推荐。切换开关或清除会重置本次路径。浏览器自身的访问记录需另行管理。

			</p>
			<div class="form-actions" style="margin-top:0">
				<button class="btn btn--ghost" onclick={exportData} disabled={dataBusy}>
					<Icon name="download" size={15} /> 导出我的数据
				</button>
				{#if deviceOnly}<DeviceRestore bind:busy={dataBusy} />{/if}
				<button class="btn btn--ghost" onclick={clearActivity} disabled={dataBusy}>清除探索历史</button>
				{#if !deviceOnly}<button class="btn btn--ghost" onclick={clearHistory} disabled={dataBusy}>清除旧版浏览历史</button>{/if}
			</div>
			{#if deviceOnly}
				<p class="small muted" style="margin-top:12px">JSON 备份包含收藏、偏好、反馈和已停用的历史。文件未加密，请妥善保存。恢复前可以先核对条数。</p>
			{/if}
			<div class="danger-zone">
				<button class="btn btn--danger" onclick={deleteAccount} disabled={dataBusy}>
					<Icon name="trash" size={15} /> {deviceOnly ? '删除本机全部数据' : '删除账户与全部数据'}
				</button>
			</div>
			<p class="small muted" style="margin-top:14px">
				{deviceOnly ? '删除会清空本机记录，已导出的备份文件仍由你保管。' : '删除后无法恢复。'}
			</p>
		</section>
		<section class="settings-section" id="copyright">
			<h2 class="settings-title">内容来源与版权声明</h2>
			<p class="settings-desc">Curiosity 是独立开发的阅读应用，未经维基媒体基金会背书。以下许可适用于相应的第三方内容。</p>
			<p class="settings-desc">百科文字来自维基百科贡献者，除另有注明外，按 <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.zh-hans" target="_blank" rel="noreferrer">CC BY-SA 4.0（署名 · 相同方式共享）</a> 提供。摘要和搜索片段经过节选、纯文本转换及重新排版。可通过各词条的原文链接查看编辑历史和其他署名要求。</p>
			<p class="settings-desc">实体描述和关系等结构化数据来自 <a href="https://www.wikidata.org/wiki/Wikidata:Copyright" target="_blank" rel="noreferrer">Wikidata</a>，按 <a href="https://creativecommons.org/publicdomain/zero/1.0/" target="_blank" rel="noreferrer">CC0</a> 提供。</p>
			{#if deviceOnly}<p class="settings-desc">离线选读根据中文维基百科的相应版本改写，沿用 CC BY-SA 4.0 许可。每篇下方的“来源版本”可以打开对应的原文。</p>{/if}
			<p class="settings-desc">词条配图来自维基共享资源。每张图片的署名和许可单独列在图下，点击图片来源可查看文件说明和使用条件。</p>
			<ThirdPartyNotices />
		</section>
	</main>

	<aside class="rail" aria-label="设置说明">
		<section class="rail-block">
			<div class="rail-title"><span>关于推荐</span></div>
			<p class="rail-note">
				Curiosity 不追求让你停留更久。推荐只负责把值得了解的概念放在你面前，是否继续读、读到哪里，都由你决定。
			</p>
		</section>
		<section class="rail-block">
			<div class="rail-title"><span>你的数据</span></div>
			<p class="rail-note">
				浏览历史与兴趣画像可查看、可导出、可删除。{deviceOnly ? '不需要登录，也不会同步到其他设备。' : '浏览记录保存在本站数据库中。'}
			</p>
			<div class="form-actions" style="margin-top:14px">
				<a class="btn btn--ghost btn--sm" href="/journey">查看我的旅程</a>
			</div>
		</section>
	</aside>
</div>
