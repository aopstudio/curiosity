import type { Entry } from './wiki';

export type Source = 'direct' | 'random' | 'search' | 'related' | 'daily' | 'directory' | 'resume' | 'back';
export type PageRef = Pick<Entry, 'pageid' | 'title' | 'qid'> & { source: Source; fromPageid?: number; eventId?: string; parentId?: string };
type Intent = Pick<PageRef, 'pageid' | 'source' | 'fromPageid'>;

// No URL parameters, persistent browser storage or summaries. A failed fetch is
// never a visit. Retain the forward branch only until the next deliberate turn.
export class Trail {
	private path: PageRef[] = [];
	private cursor = -1;
	private pending?: Intent;
	private replay?: PageRef[];
	home?: number;
	restoring = false;

	get current(): PageRef | undefined { return this.path[this.cursor]; }
	get steps() { return this.path.slice(0, this.cursor + 1); }

	clear() {
		this.path = [];
		this.cursor = -1;
		this.replay = undefined;
		this.pending = this.home = undefined;
		this.restoring = false;
	}

	plan(pageid: number, source: Source, fromPageid?: number) {
		this.replay = undefined;
		this.pending = { pageid, source, fromPageid };
	}

	link(e: MouseEvent, id: number, source: Source, from?: number) {
		if (!e.defaultPrevented && !e.button && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey)
			this.plan(id, source, from);
	}

	resume(e: MouseEvent, steps: PageRef[]) {
		const last = steps.at(-1);
		if (!last || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
		this.plan(last.pageid, 'resume');
		this.replay = steps;
	}

	visit({ pageid, qid, title }: Pick<Entry, 'pageid' | 'qid' | 'title'>, origin?: Source, eventId?: string): PageRef {
		const intent = this.pending?.pageid === pageid ? this.pending : undefined;
		this.pending = undefined;
		const replay = this.replay;
		this.replay = undefined;
		const index = this.path.findIndex(step => step.pageid === pageid);
		const source = origin ?? intent?.source ?? (index < 0 ? 'direct' : 'back');
		const ref: PageRef = { pageid, title, qid, source };
		if (source === 'related' && intent?.fromPageid && intent.fromPageid === this.current?.pageid) {
			ref.fromPageid = intent.fromPageid;
		}
		if (ref.source === 'related' && !ref.fromPageid) ref.source = 'direct';
		if (eventId) {
			ref.eventId = eventId;
			ref.parentId = ref.fromPageid ? this.current?.eventId :
				source === 'resume' ? replay?.at(-1)?.eventId :
				source === 'back' ? this.path[index]?.eventId : undefined;
		}
		if (source === 'resume' && replay?.length) {
			this.path = [...replay.slice(0,-1), ref].slice(-80);
			this.cursor = this.path.length - 1;
		} else if (index >= 0 && (source === 'back' || ref.fromPageid)) {
			this.cursor = index;
			this.path[index] = { ...this.path[index], title, qid, eventId };
		} else {
			this.path = ref.fromPageid ? [...this.steps, ref].slice(-80) : [ref];
			this.cursor = this.path.length - 1;
		}
		return ref;
	}
}

export const trail = new Trail();
