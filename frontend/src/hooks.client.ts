// Embedded WebViews can predate the AbortSignal helpers even when fetch,
// AbortController and IndexedDB work. Install only the missing methods.
export function init() {
	if (!AbortSignal.prototype.throwIfAborted) {
		AbortSignal.prototype.throwIfAborted = function () {
			if (this.aborted) throw this.reason ?? new DOMException('Aborted','AbortError');
		};
	}
	if (!AbortSignal.timeout) {
		AbortSignal.timeout = ms => {
			const controller = new AbortController();
			setTimeout(() => controller.abort(new DOMException('Timed out','TimeoutError')), ms);
			return controller.signal;
		};
	}
	if (!AbortSignal.any) {
		AbortSignal.any = sources => {
			const controller = new AbortController();
			const signals = Array.from(sources);
			function cancel(event:Event) {
				for (const signal of signals) signal.removeEventListener('abort',cancel);
				controller.abort((event.target as AbortSignal).reason);
			}
			const stopped = signals.find(s=>s.aborted);
			if (stopped) controller.abort(stopped.reason);
			else for (const signal of signals) signal.addEventListener('abort',cancel,{once:true});
			return controller.signal;
		};
	}
}
