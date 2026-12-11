export type Step = { name: string; done: boolean; partial: boolean; note: string }
export type TrackFile = {
	channels?: number
	name: string
	file: string
	title: string
	track: string
	disc: string
	length: number
	format: string
	dr: string
	lyrics: 'lrc' | 'txt' | 'instr' | 'none'
	checks: boolean[]
}
export type Issue = { text: string; level: string; action?: string }
export type Album = {
	path: string
	name: string
	artist: string
	artist_is_albumartist: boolean
	artist_override: string
	title_override: string
	album: string
	new_title: string
	folder?: string
	year: string
	release_year: string
	master_year: string
	edition_name: string
	catalog: string
	country: string
	media: string
	version: string
	edition: string
	discogs: string
	master?: string
	mbid: string
	dr: string
	mtime: number
	tracks: number
	cover: { w: number; h: number; bytes: number; embedded: boolean } | null
	lyrics: { synced: number; plain: number; instrumental: number; missing: number }
	files: TrackFile[]
	steps: Step[]
	steps_done: number
	issues: Issue[]
	missing?: Missing[]
	status: 'needs' | 'ready' | 'fixed'
}
export type Missing = { step: string; label: string; count: number; of: number; tracks: string[]; optional?: boolean; action?: 'album'; note?: string }  // action: fixed in the tag editor, not by a step (ADR 0116)
export type Job = { state: string; path: string | null; queue: string[]; step?: string }
export type LogLine = { t: string; k: string; m: string }

export async function api<T = any>(u: string, o?: RequestInit): Promise<T> {
	const r = await fetch(u, o)
	if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText)
	return r.json()
}
export const post = <T = any>(u: string, b: unknown) =>
	api<T>(u, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(b) })

const CHANNELS: Record<number, string> = { 1: 'Mono', 2: 'Stereo', 3: '3.0', 4: '4.0', 5: '5.0', 6: '5.1', 7: '6.1', 8: '7.1' }
export const channelLabel = (n?: number) => (n ? CHANNELS[n] || `${n} ch` : '')
export const title = (a: Album) => a.album || a.name
export const mmss = (n: number) => (n ? Math.floor(n / 60) + ':' + String(n % 60).padStart(2, '0') : '')
export const fmtBytes = (n: number) => (n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : n >= 1024 ? Math.round(n / 1024) + ' KB' : n + ' B')
export const coverUrl = (a: Album) => `/api/cover?path=${encodeURIComponent(a.path)}&v=${a.mtime}`
export const STATUS = { needs: 'Needs input', ready: 'Incomplete', fixed: 'Fixed' }

export type MovePreview = { library: string; album_dir: string; files: { from: string; name: string; exists: boolean }[]; artwork: string[]; problems: string[]; can_move: boolean; stays: string }
export type CoverItem = { url: string; w: number; h: number; bytes: number }
export type Covers = { front: CoverItem[]; back: CoverItem[]; leaflet: CoverItem[]; media: CoverItem[]; box?: CoverItem[]; discs?: number[] }
export type Chip = { tag?: string; text?: string; fmt?: string; pad?: number; fallback?: string; optional?: boolean }
export type Tpl = { folders: Chip[][]; disc_folder: Chip[] | null; filename: Chip[] }
export type IdentifyPlanFile = {
	path: string
	relative: string
	method: 'recording' | 'position' | 'title' | 'unmatched' | string
	score: number | null
	recording: string | null
	fingerprint?: string
	fp_tagged?: boolean
	tags: Record<string, string[]>
	target: string
}
export type IdentifyPlan = {
	kind: string
	version: number
	album: string
	release: { id: string; title: string; artist: string; date: string; releasegroupid: string }
	confidence: number
	match: { recording: number; position: number; title: number; unmatched: number; mean_score: number | null }
	files: IdentifyPlanFile[]
}
export type PlanApplyResultEntry = {
	path: string
	result: string
	target?: string
	changes?: Record<string, string[]>
	before?: Record<string, string[]>
	error?: string
	final?: string
	mode?: string
	verified?: boolean
}
export type PlanApplyResult = { results: PlanApplyResultEntry[]; failures: number; applied: boolean }
export type LibraryStatus = {
	phase: string; message: string; error: string; artists: number; albums: number; tracks: number
	planned: { from: string; to: string }[]; waiting: number
	unplaced: { path: string; reason: string }[]; skipped: { path: string; reason: string }[]
	recent: { t: number; text: string }[]; moved?: { t: number; from: string; to: string }[]; last_scan: number; last_full: number
	root: string; apply: boolean; cooldown: number; interval: number
}
