import { api, deviceOnly } from './api';
import { candidatePool, hydrate } from './dailySources';
import { blocked, clearDaily, codeFor, dayKey, memo, mix, permitted, recall,
	type Candidate, type DailyContext } from './daily';

const endpoint = '/api/recommendations/directory';

type IssueDay = Pick<DailyContext, 'date' | 'timezone'>;

// A phone can wake in another timezone without navigating or reloading the page.
export function watchIssueDay(current: () => IssueDay | undefined, refresh: () => void) {
	function check() {
		if (document.hidden) return;
		const scope = current();
		if (!scope) return;
		const today = new Intl.DateTimeFormat('sv-SE', {
			timeZone: deviceOnly ? undefined : scope.timezone
		}).format(new Date());
		if (today !== scope.date) refresh();
	}
	const timer = setInterval(check, 60000);
	document.addEventListener('visibilitychange', check);
	return () => {
		clearInterval(timer);
		document.removeEventListener('visibilitychange', check);
	};
}

export async function saveIssue(context:DailyContext, items:Candidate[], signal:AbortSignal) {
	const { date, version, revision } = context;
	if (context.retain_daily) {
		const result = await api.post<{revision: string}>(endpoint,{date,version,revision,items:items.map(codeFor)},signal);
		context.revision = result.revision;
	} else {
		try { sessionStorage.setItem(dayKey,memo(context,items)); }
		catch { return '浏览器未允许会话存储，刷新后可能会换一组。'; }
	}
	return '';
}

// The discovery preview and the full issue must use the same daily ordering.
export async function loadIssue(categories:Record<string,string[]>,signal:AbortSignal) {
	let pool:Candidate[] = [];
	let note = '';
	const data = await api.get<DailyContext>(endpoint, signal);
	signal.throwIfAborted();
	if (!data.enabled) throw new Error('站点已关闭联网检索，仍可查看个人目录。');
	let cached = data.items;
	if (data.retain_daily) clearDaily();
	else {
		try { cached = recall(data,sessionStorage.getItem(dayKey)); }
		catch { cached = []; }
		if (!cached.length) clearDaily();
	}
	const excluded = blocked(data.profile);
	const valid = cached.filter(p=>!excluded.has(p.pageid) && permitted(p,data.profile));
	let next: Candidate[] = valid.length ? await hydrate(valid,data,signal) : [];
	if (!next.length || next.length < cached.length) {
		const available = await candidatePool(data,categories,signal);
		signal.throwIfAborted();
		pool = available;
		if (next.length) {
			for (const p of next) excluded.add(p.pageid);
			const count = data.preferences.daily_count - next.length;
			if (count > 0) next = [...next,...mix(pool,{...data.preferences,daily_count:count},excluded,data.profile.rules)];
		} else next = mix(pool,data.preferences,excluded,data.profile.rules);
		if (!next.length) throw new Error('今天还没有可用的候选。可以稍后重试或调整兴趣。');
		note = await saveIssue(data,next,signal);
	}
	signal.throwIfAborted();
	return {data,picks:next,pool,note};
}
