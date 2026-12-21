const WEEKDAYS = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六'];

export function parseLocalDate(dateStr: string): Date {
	const [y, m, d] = dateStr.split('-').map(Number);
	return new Date(y, (m || 1) - 1, d || 1);
}

export function formatDateCN(dateStr: string): string {
	if (!dateStr) return '';
	const d = parseLocalDate(dateStr);
	return `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日`;
}

export function formatMonthDay(dateStr: string): string {
	const d = parseLocalDate(dateStr);
	return `${d.getMonth() + 1} 月 ${d.getDate()} 日`;
}

export function weekdayCN(dateStr: string): string {
	return WEEKDAYS[parseLocalDate(dateStr).getDay()];
}

export function formatTime(iso: string): string {
	const d = new Date(iso);
	if (Number.isNaN(d.getTime())) return '';
	return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false });
}

export function timeAgo(iso: string | null | undefined): string {
	if (!iso) return '';
	const then = new Date(iso);
	if (Number.isNaN(then.getTime())) return '';
	const now = new Date();
	const diff = Math.max(0, now.getTime() - then.getTime());
	const mins = Math.floor(diff / 60000);
	if (mins < 1) return '刚刚';
	if (mins < 60) return `${mins} 分钟前`;
	const hours = Math.floor(mins / 60);
	if (hours < 24 && then.getDate() === now.getDate()) return `${hours} 小时前`;
	const days = Math.floor(diff / 86400000);
	if (days < 1) return `昨天 ${formatTime(iso)}`;
	if (days < 7) return `${days} 天前`;
	return `${then.getMonth() + 1} 月 ${then.getDate()} 日`;
}

export function formatDateTime(iso: string): string {
	const d = new Date(iso);
	if (Number.isNaN(d.getTime())) return '';
	return `${d.getMonth() + 1} 月 ${d.getDate()} 日 ${formatTime(iso)}`;
}

export function firstChar(name: string | null | undefined): string {
	if (!name) return '好';
	return Array.from(name.trim())[0] ?? '好';
}

export function pct(value: number, digits = 0): string {
	return `${(value * 100).toFixed(digits)}%`;
}

export function readingMinutes(seconds: number): string {
	if (!seconds) return '';
	if (seconds < 60) return `${seconds} 秒`;
	return `${Math.round(seconds / 60)} 分钟`;
}

export function clamp(v: number, min: number, max: number): number {
	return Math.min(max, Math.max(min, v));
}
