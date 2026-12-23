export const deviceOnly = import.meta.env.VITE_DEVICE_ONLY === 'true';
export const TOKEN_KEY = 'curiosity_token';

export class ApiError extends Error {
	status: number;
	constructor(message: string, status = 0) {
		super(message);
		this.name = 'ApiError';
		this.status = status;
	}
}

// Pin a tab to its original identity until the storage event reloads it.
// Never let an old screen send its pending actions with another user's token.
let activeToken: string | null | undefined;

export function getToken(): string | null {
	if (deviceOnly) return null;
	if (activeToken !== undefined) return activeToken;
	if (typeof localStorage === 'undefined') return null;
	try {
		return activeToken = localStorage.getItem(TOKEN_KEY);
	} catch {
		return null;
	}
}

export function setToken(token: string | null): void {
	if (deviceOnly) return;
	activeToken = token;
	if (typeof localStorage === 'undefined') return;
	try {
		if (token) localStorage.setItem(TOKEN_KEY, token);
		else localStorage.removeItem(TOKEN_KEY);
	} catch {
		/* storage may be unavailable in private mode */
	}
}

async function parseError(res: Response): Promise<string> {
	try {
		const data = await res.json();
		if (typeof data?.detail === 'string') return data.detail;
		if (Array.isArray(data?.detail)) {
			return data.detail.map((d: { msg?: string }) => d.msg || '').join('；') || '请求有误';
		}
		return JSON.stringify(data?.detail ?? data).slice(0, 200);
	} catch {
		return res.statusText || '请求失败';
	}
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
	if (deviceOnly) {
		const { deviceRequest } = await import('./device');
		return await deviceRequest(path, options) as T;
	}
	const headers = new Headers(options.headers || {});
	if (options.body && !(options.body instanceof FormData)) {
		headers.set('Content-Type', 'application/json');
	}
	const token = getToken();
	if (token) headers.set('Authorization', `Bearer ${token}`);
	let res: Response;
	try {
		res = await fetch(path, { ...options, headers, cache: 'no-store', referrerPolicy: 'no-referrer',
			signal: AbortSignal.any([AbortSignal.timeout(25000), ...(options.signal ? [options.signal] : [])]) });
	} catch {
		throw new ApiError('无法连接到服务，请检查网络或稍后再试', 0);
	}
	if (token !== getToken()) throw new ApiError('账户已切换');
	if (!res.ok) {
		const detail = await parseError(res);
		throw new ApiError(detail, res.status);
	}
	const type = res.headers.get('content-type') || '';
	if (type.includes('application/json')) return (await res.json()) as T;
	return (await res.text()) as unknown as T;
}

export const api = {
	get<T>(path: string, signal?: AbortSignal): Promise<T> {
		return request<T>(path, { signal });
	},
	post<T>(path: string, body: unknown = {}, signal?: AbortSignal): Promise<T> {
		return request<T>(path, { method: 'POST', signal, body: JSON.stringify(body) });
	},
	patch<T>(path: string, body: unknown): Promise<T> {
		return request<T>(path, { method: 'PATCH', body: JSON.stringify(body) });
	},
	del<T>(path: string): Promise<T> {
		return request<T>(path, { method: 'DELETE' });
	},
	async download(path: string, fallbackName: string) {
		let blob: Blob;
		if (deviceOnly) {
			const json = JSON.stringify(await request(path));
			const { Capacitor, registerPlugin } = await import('@capacitor/core');
			if (Capacitor.isNativePlatform()) {
				const picker = registerPlugin<{ save(options:{json:string}):Promise<{saved:boolean}> }>('CuriosityBackup');
				const result = await picker.save({json});
				return result.saved ? 'saved' : 'cancelled';
			}
			blob = new Blob([json], { type: 'application/json' });
		} else blob = await fetchExport(path);
		const url = URL.createObjectURL(blob);
		const a = document.createElement('a');
		a.href = url;
		a.download = fallbackName;
		document.body.appendChild(a);
		a.click();
		a.remove();
		setTimeout(() => URL.revokeObjectURL(url), 2000);
		return 'download';
	}
};

async function fetchExport(path: string) {
	const token = getToken();
	const res = await fetch(path, {
		headers: token ? { Authorization: `Bearer ${token}` } : undefined
	});
	if (!res.ok) throw new ApiError(await parseError(res), res.status);
	return res.blob();
}
