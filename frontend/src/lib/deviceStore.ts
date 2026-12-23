import { lineage, type Step } from './atlas';
import type { Library } from './backup';
import type { PickCode } from './daily';

export type Reader = Library & {
	id:string;
	batch?: { date:string; revision:string; items:PickCode[] };
};

export function newId() {
	return Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2,'0')).join('');
}

type State = Omit<Reader, 'visits' | 'saved'> & { revision:string; first:number };
type HistoryRead = 'all' | 'profile' | 'recent' | 'count' | 'append';
export type Access = {
	write?:boolean;
	expireBatch?:boolean;
	saved?:boolean;
	saveBookmarks?:boolean;
	history?:HistoryRead;
	event?: Pick<Step,'event_id'|'parent_id'>;
	replaceVisits?:boolean;
	signal?:AbortSignal|null;
};
type Snapshot = { revision:string; count:number };
const quota = '本机数据未保存，请检查存储空间后重试。';

// Negative integer keys give newest-first getAll() on every supported WebView.
// Use insertion order, not the wall clock, for path reconstruction.
function replaceHistory(store:IDBObjectStore, entries:Step[]) {
	store.clear();
	entries.forEach((event,i) => store.add(event,i-entries.length));
	return -entries.length;
}

function openStore(empty:()=>Reader):Promise<IDBDatabase> {
	return new Promise((resolve,reject)=>{
		let blocked = false;
		const open = indexedDB.open('curiosity-device',2);
		open.onblocked = () => {
			blocked = true;
			reject(new Error('请关闭其他打开 Curiosity 的页面，再重试本机存储升级。'));
		};
		open.onupgradeneeded = ({oldVersion}) => {
			const tx = open.transaction!;
			if (blocked) { tx.abort(); return; }
			const db = open.result;
			const reader = oldVersion ? tx.objectStore('reader') : db.createObjectStore('reader');
			const events = db.createObjectStore('visits');
			events.createIndex('event_id','event_id',{unique:true});
			events.createIndex('event_type','event_type');
			const old = reader.get('v1');
			old.onsuccess = () => {
				try {
					const {saved,visits,...meta}:Reader = old.result ?? empty();
					if (!Array.isArray(saved) || !Array.isArray(visits) || !meta.id || !meta.prefs || !meta.rules)
						throw new Error('无法读取旧数据');
					const rows = visits.reverse().map(v => ({...v,event_id:v.event_id || newId()}));
					const first = replaceHistory(events,lineage(rows).reverse());
					reader.put(saved,'saved');
					reader.put({...meta,first,revision:newId()},'state');
					reader.delete('v1');
				} catch { tx.abort(); }
			};
		};
		open.onerror = () => reject(new Error('无法打开或升级本机存储。请检查可用空间，保留原数据后重试。'));
		open.onsuccess = () => {
			const db = open.result;
			if (blocked) { db.close(); return; }
			db.onversionchange = () => db.close();
			resolve(db);
		};
	});
}

function read<T>(request:IDBRequest<T>):Promise<T> {
	return new Promise((resolve,reject)=>{
		request.onsuccess = () => resolve(request.result);
		request.onerror = () => reject(request.error);
	});
}
async function loadHistory(events:IDBObjectStore, access:Access, enabled:boolean) {
	if (access.history === 'all') return read<Step[]>(events.getAll());
	if (!enabled) return [];
	if (access.history === 'profile') return read<Step[]>(events.getAll(undefined,500));
	if (access.history === 'recent') return read<Step[]>(events.index('event_type').getAll('open',50));
	if (access.history === 'append' && access.event) {
		const index = events.index('event_id');
		const ids = [access.event.event_id,access.event.parent_id].filter((id):id is string => !!id);
		const rows = await Promise.all(ids.map(id=>read<Step | undefined>(index.get(id))));
		return rows.filter((v):v is Step => !!v);
	}
	return [];
}

// Only await IndexedDB requests inside the transaction. In particular, never
// open a file picker or fetch a title between the read and the commit.
export async function withReader(access:Access, empty:()=>Reader,
		run:(state:Reader,snapshot:Snapshot)=>unknown):Promise<unknown> {
	const db = await openStore(empty);
	try {
		access.signal?.throwIfAborted();
		const tx = db.transaction(['reader','visits'],access.write || access.expireBatch ? 'readwrite' : 'readonly');
		const finished = new Promise<void>((resolve,reject)=>{
			tx.oncomplete = () => resolve();
			tx.onabort = () => reject(new Error(quota));
		});
		const abort = () => { try { tx.abort(); } catch { /* already committed */ } };
		access.signal?.addEventListener('abort',abort,{once:true});
		try {
			const store = tx.objectStore('reader');
			const events = tx.objectStore('visits');
			const meta = await read<State>(store.get('state'));
			const [saved,visits,count] = await Promise.all([
				access.saved ? read<Reader['saved']>(store.get('saved')) : [],
				loadHistory(events,access,meta.prefs.history_enabled),
				access.history === 'count' ? read(events.count()) : 0
			]);
			access.signal?.throwIfAborted();
			const {first,revision,...rest} = meta;
			const reader = {...rest,saved,visits};
			const length = visits.length;
			const result = run(reader,{revision,count});
			// Discard yesterday's identifiers on first use, even if the next action is a read.
			if (access.write || (access.expireBatch && meta.batch && !reader.batch)) {
				let start = first;
				if (access.replaceVisits) start = replaceHistory(events,reader.visits);
				else if (access.history === 'append' && reader.visits.length > length)
					events.add(reader.visits[0],--start);
				if (access.saveBookmarks) store.put(reader.saved,'saved');
				const {saved:_,visits:__,...next} = reader;
				store.put({...next,first:start,revision:newId()},'state');
			}
			await finished;
			return result;
		} catch (err) {
			abort();
			await finished.catch(()=>{});
			access.signal?.throwIfAborted();
			if (err instanceof DOMException) throw new Error(quota);
			throw err;
		} finally {
			access.signal?.removeEventListener('abort',abort);
		}
	} finally { db.close(); }
}
