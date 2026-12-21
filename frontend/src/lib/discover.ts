import type { Hit, preview } from './wiki';

export async function discover(hits: Hit[], current: number | undefined, signal: AbortSignal, read: typeof preview) {
	const seen = new Set([current]);
	let attempts = 0;
	for (const { pageid } of hits) {
		signal.throwIfAborted();
		if (seen.has(pageid)) continue;
		seen.add(pageid);
		if (++attempts > 3) break;
		try {
			const result = await read(pageid, signal);
			signal.throwIfAborted();
			if (!result.ambiguous && !result.redirect && result.entry.summary.trim()) return result;
		} catch {
			signal.throwIfAborted();
		}
	}
	throw new Error('暂时未能获取可读导言，请重试或搜索其他词条。');
}
