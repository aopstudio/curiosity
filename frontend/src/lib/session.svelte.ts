import { clearDaily } from './daily';
import { trail, type PageRef } from './trail.svelte';
import { toast } from './toast.svelte';
import { api, ApiError, getToken, setToken } from './api';
import type { Preferences, ProfilePayload, Taxonomy, UserPublic } from './types';

const SID_KEY = 'curiosity_sid';

function getSessionId(): string {
	if (typeof sessionStorage === 'undefined') return 'server';
	try {
		let sid = sessionStorage.getItem(SID_KEY);
		if (!sid) {
			sid =
				typeof crypto !== 'undefined' && 'randomUUID' in crypto
					? crypto.randomUUID()
					: `s_${Math.random().toString(36).slice(2)}${Date.now()}`;
			sessionStorage.setItem(SID_KEY, sid);
		}
		return sid;
	} catch {
		return 'session';
	}
}

class Session {
	user = $state<UserPublic | null>(null);
	prefs = $state<Preferences | null>(null);
	taxonomy = $state<Taxonomy | null>(null);
	ready = $state(false);
	error = $state<string | null>(null);
	booting: Promise<void> | null = null;
	private mediaBound = false;

	domainInfo(domainId: string) {
		return this.taxonomy?.domains.find((d) => d.id === domainId) ?? null;
	}

	domainName(domainId: string) {
		return this.domainInfo(domainId)?.name ?? domainId;
	}

	async bootstrap(force = false): Promise<void> {
		if (this.booting && !force) return this.booting;
		this.booting = (async () => {
			this.error = null;
			try {
				let token = getToken();
				let me: UserPublic | null = null;
				if (token) {
					try {
						me = await api.get<UserPublic>('/api/auth/me');
					} catch (err) {
						if (err instanceof ApiError && err.status === 401) {
							setToken(null);
							token = null;
						} else {
							throw err;
						}
					}
				}
				if (!me) {
					const created = await api.post<{ token: string; user: UserPublic }>('/api/auth/guest', {});
					setToken(created.token);
					me = created.user;
				}
				this.user = me;
				const [taxonomy, prefs] = await Promise.all([
					api.get<Taxonomy>('/api/taxonomy'),
					api.get<Preferences>('/api/preferences')
				]);
				this.taxonomy = taxonomy;
				this.prefs = prefs;
				this.ready = true;
				this.applyTheme();
				this.bindSystemTheme();
			} catch (err) {
				this.error = err instanceof Error ? err.message : '加载失败';
				this.ready = false;
			}
		})();
		return this.booting;
	}

	bindSystemTheme() {
		if (this.mediaBound || typeof window === 'undefined' || !window.matchMedia) return;
		this.mediaBound = true;
		const mq = window.matchMedia('(prefers-color-scheme: dark)');
		mq.addEventListener('change', () => {
			if ((this.prefs?.theme ?? 'auto') === 'auto') this.applyTheme();
		});
	}

	applyTheme() {
		if (typeof document === 'undefined') return;
		const pref = this.prefs?.theme ?? 'auto';
		const dark =
			pref === 'dark' ||
			(pref === 'auto' &&
				typeof window !== 'undefined' &&
				window.matchMedia('(prefers-color-scheme: dark)').matches);
		document.documentElement.dataset.theme = dark ? 'dark' : 'light';
		const meta = document.querySelector('meta[name="theme-color"]');
		if (meta) meta.setAttribute('content', dark ? '#1b2127' : '#F6F3EC');
	}

	async refreshUser() {
		this.user = await api.get<UserPublic>('/api/auth/me');
	}

	async refreshPrefs() {
		this.prefs = await api.get<Preferences>('/api/preferences');
		this.applyTheme();
	}

	async savePreferences(patch: Partial<Preferences>): Promise<Preferences> {
		const prefs = await api.patch<Preferences>('/api/preferences', patch);
		this.prefs = prefs;
		this.applyTheme();
		return prefs;
	}

	async saveProfile(patch: {
		manual_weights?: Record<string, number>;
		seed_domains?: string[];
		excluded_domains?: string[];
	}): Promise<ProfilePayload> {
		const payload = await api.patch<ProfilePayload>('/api/profile', patch);
		if (this.prefs) {
			this.prefs = {
				...this.prefs,
				seed_domains: payload.seed_domains,
				excluded_domains: payload.excluded_domains,
				manual_weights: payload.manual_weights
			};
		}
		return payload;
	}

	async login(email: string, password: string) {
		const res = await api.post<{ token: string; user: UserPublic }>('/api/auth/login', {
			email,
			password
		});
		trail.clear();
		clearDaily();
		setToken(res.token);
		this.user = res.user;
		await this.refreshPrefs();
	}

	async logout() {
		trail.clear();
		clearDaily();
		setToken(null);
		this.user = null;
		this.prefs = null;
		this.ready = false;
		this.booting = null;
		await this.bootstrap(true);
	}

	resetReading() {
		trail.clear();
		this.resetDaily();
	}

	resetDaily() {
		clearDaily();
		try {
			localStorage.setItem('curiosity_privacy_change', String(Date.now()));
		} catch { /* Other tabs will re-check consent on the server. */ }
	}

	async record(ref: PageRef, event_type: 'open' | 'read') {
		if (!this.prefs?.history_enabled || !this.user) return;
		const uid = this.user.id;
		const { pageid, qid, source, fromPageid } = ref;
		try {
			await api.post('/api/activity', {
				pageid, qid, source, from_pageid: fromPageid, event_type,
				version: this.prefs.history_version, event_id: globalThis.crypto?.randomUUID?.()
			});
		} catch {
			if (this.user?.id === uid) toast.show('本次探索未保存，可继续阅读。');
		}
	}

	async track(
		eventType: string,
		itemId: string | null = null,
		source: string | null = null,
		metadata: Record<string, unknown> = {}
	): Promise<void> {
		try {
			const token = getToken();
			if (!token) return;
			await fetch('/api/events', {
				method: 'POST',
				headers: {
					'Content-Type': 'application/json',
					Authorization: `Bearer ${token}`
				},
				body: JSON.stringify({
					event_type: eventType,
					item_id: itemId,
					source,
					session_id: getSessionId(),
					metadata
				}),
				keepalive: true
			});
		} catch {
			/* analytics must never break reading */
		}
	}
}

export const session = new Session();
export { getSessionId };
