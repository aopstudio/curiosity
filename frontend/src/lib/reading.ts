import type { Visit } from './types';
import type { PageRef } from './trail.svelte';

export const sourceLabels: Record<Visit['source'], string> = {
	direct: '直接打开', random: '随机发现', search: '主动搜索', related: '关联跳转',
	daily: '每日推荐', directory: '我的目录', resume: '继续阅读', back: '返回'
};

// Visits are newest first. Only a recorded edge can extend a chain. A
// timestamp next to another timestamp does not imply a connection.
export function pathTo(visits: Visit[], index: number, names: Map<number, string>): PageRef[] {
	const result: PageRef[] = [];
	const seen = new Set<number>();
	while (index >= 0 && index < visits.length) {
		const { pageid, qid, source, from_pageid } = visits[index];
		if (seen.has(pageid)) break;
		seen.add(pageid);
		result.unshift({ pageid, qid, source, title: names.get(pageid) ?? '词条 #' + pageid,
			...(from_pageid ? {fromPageid: from_pageid} : {}) });
		if (!from_pageid) break;
		const next = visits.findIndex((v, i) => i > index && v.pageid === from_pageid);
		if (next < 0 && !seen.has(from_pageid)) {
			result.unshift({ pageid: from_pageid, qid: null, source: 'direct', title: names.get(from_pageid) ?? '词条 #' + from_pageid });
		}
		index = next;
	}
	return result;
}
