'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { FolderOpen, LayoutGrid, List, RefreshCw, Search, Settings, Square } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Progress } from '@/components/ui/progress'
import { Skeleton } from '@/components/ui/skeleton'
import { AlbumList, type TableSort, tableCompare } from '@/components/album-list'
import { AlbumEdit, CleanupDialog, CoverDelete, JobRunning, LyricsEdit, SettingsDialog, Shell, TagEditor } from '@/components/dialogs'
import { CopyBtn, CoverImg, IdBadge, Inspector } from '@/components/inspector'
import { LibraryDialog, LibraryIndicator, useLibrary } from '@/components/library'
import { DiscogsDialog, IdentifyDialog, MbDialog } from '@/components/releases'
import { RunFixesDialog, isFixedAlbum } from '@/components/run-fixes'
import { Album, Job, LogLine, MovePreview, STATUS, TrackFile, api, post, title } from '@/lib/api'

const player = typeof Audio !== 'undefined' ? new Audio() : (null as unknown as HTMLAudioElement)

const FILTERS = [
	{ id: 'all', label: 'All albums' },
	{ id: 'needs', label: 'Needs input' },
	{ id: 'ready', label: 'Incomplete' },
	{ id: 'fixed', label: 'Fixed' },
	{ id: 'optional', label: 'Optional' },  // Fixed albums with optional items open, not a status (ADR 0114)
] as const
const inFilter = (x: Album, f: string) => f === 'all' || x.status === f || (f === 'optional' && x.status === 'fixed' && !!x.missing?.some(m => m.optional))
const TONE = { needs: 'bg-rose-100 border-rose-200/70', ready: 'bg-sky-100 border-sky-200/70', fixed: 'bg-emerald-100 border-emerald-200/70' }
const BADGE = { needs: 'bg-rose-600 text-white', ready: 'bg-sky-600 text-white', fixed: 'bg-emerald-600 text-white' }
const SORT_KEYS = ['recent', 'name', 'artist', 'status']
const SORT_NAMES: Record<string, string> = { recent: 'Newest', name: 'Title', artist: 'Artist', status: 'Status' }
const ORDER = { needs: 0, ready: 1, fixed: 2 }
const SORTS: Record<string, (a: Album, b: Album) => number> = {
	recent: (a, b) => b.mtime - a.mtime,
	name: (a, b) => title(a).localeCompare(title(b)),
	artist: (a, b) => (a.artist || '').localeCompare(b.artist || '') || title(a).localeCompare(title(b)),
	status: (a, b) => ORDER[a.status] - ORDER[b.status] || title(a).localeCompare(title(b)),
}
const Pill = ({ className = '', ...p }: React.ComponentProps<'span'>) => (
	<span {...p} className={`inline-flex h-5 shrink-0 items-center rounded-full px-2 text-[11px] font-medium ${className}`} />
)

export default function Page() {
	const [albums, setAlbums] = useState<Album[]>([])
	const [loading, setLoading] = useState(true)
	const [area, setArea] = useState<'staging' | 'library'>('staging')
	const [view, setView] = useState<'cards' | 'list'>('cards')
	const [tableSort, setTableSort] = useState<TableSort | null>(null)
	const areaRef = useRef<'staging' | 'library'>('staging'), libPath = useRef(''), offerDelete = useRef(false)
	const [filter, setFilter] = useState('all')
	const [q, setQ] = useState(''), [searchOpen, setSearchOpen] = useState(false)  // below 1800 px the search is an icon until opened (ADR 0115)
	const [sort, setSort] = useState('recent')
	const [selected, setSelected] = useState<string | null>(null)
	const [job, setJob] = useState<Job>({ state: 'idle', path: null, queue: [] })
	const lib = useLibrary()
	const [mv, setMv] = useState<MovePreview | null>(null)
	const [working, setWorking] = useState<{ path: string; steps: string[] } | null>(null)
	const [log, setLog] = useState<LogLine[]>([])
	const [dlg, setDlg] = useState<{ kind: string; tab?: string; file?: string; path?: string } | null>(null)
	const [tagTab, setTagTab] = useState<string | null>(null)
	const [cerr, setCerr] = useState(''), [moving, setMoving] = useState(false), [coverBusy, setCoverBusy] = useState<string | null>(null), [coverTick, setCoverTick] = useState(0)
	const [kreload, setKreload] = useState(0)
	const [playing, setPlaying] = useState<string | null>(null)
	const openSearch = () => { setSearchOpen(true); setTimeout(() => searchRef.current?.focus()) }
	const since = useRef(0), ticks = useRef(0), poll = useRef<ReturnType<typeof setTimeout>>(undefined), searchRef = useRef<HTMLInputElement>(null)

	const a = albums.find(x => x.path === selected) || null
	// the disc the cover fields edit (ADR 0098); undefined: all discs. Kept per album, so another album starts at all discs
	const [discSel, setDiscSel] = useState<{ path: string; disc: number } | null>(null)
	const coverDisc = a && discSel?.path === a.path ? discSel.disc : undefined
	const load = useCallback(async (path = '', fresh = false, quiet = false) => {
		if (!path && areaRef.current === 'library') path = libPath.current
		if (!quiet) setLoading(true)
		try {
			const q = [path ? 'path=' + encodeURIComponent(path) : '', fresh ? 'fresh=1' : ''].filter(Boolean).join('&')
			const r = await api('/api/albums' + (q ? '?' + q : ''))
			setAlbums(r.albums)
			return r.albums as Album[]
		} finally { if (!quiet) setLoading(false) }
	}, [])
	const switchArea = async (next: 'staging' | 'library') => {
		if (next === areaRef.current) return
		areaRef.current = next
		localStorage.setItem('tagwright-area', next)
		setArea(next); setSelected(null); setAlbums([]); setQ('')
		try { await load() } catch (e: any) { toast.error(e.message) }
	}
	const chooseView = (next: 'cards' | 'list') => {
		setView(next)
		localStorage.setItem('tagwright-view', next)
	}
	// The watcher moved or removed files (a corrected artist name puts an album in another folder): the board must not
	// keep the old card. It reloads, without the skeleton, when the library reports new activity (ADR 0067).
	// When it moved the files of the open album (a new catalog number renames the folder), the selection follows the
	// album to its new folder and an open Tag Editor reads the files again, so later edits find them.
	const seenActivity = useRef<number | null>(null)
	const activity = lib.st ? (lib.st.recent?.[0]?.t ?? 0) : null  // 0: loaded, nothing happened yet
	useEffect(() => {
		if (activity === null || activity === seenActivity.current) return
		const prev = seenActivity.current
		seenActivity.current = activity
		if (prev === null) return
		const mine = (lib.st?.moved ?? []).filter(m => m.t > prev && (m.from === selected || m.to === selected))
		const to = mine.find(m => m.from === selected)?.to
		if (to && to !== selected) setSelected(to)
		if (mine.length) setKreload(n => n + 1)
		if (areaRef.current === 'library') void load('', false, true).catch(() => {})
	}, [activity, load, selected, lib.st?.moved])
	const refreshOne = useCallback(async (path: string) => {
		try {
			const s = await api<Album>('/api/album?path=' + encodeURIComponent(path))
			setAlbums(l => l.map(x => (x.path === path ? s : x)))
		} catch (e: any) {
			// the album's folder is gone (the watcher moved it): drop the card instead of keeping a stale one
			if (/no flac files|no such|not found|outside/i.test(String(e?.message))) setAlbums(l => l.filter(x => x.path !== path))
		}
	}, [])
	const addLog = (lines: string[]) => {
		setLog(l => [...l, ...lines.map(raw => {
			let t = new Date().toTimeString().slice(0, 8), m = raw
			try { const j = JSON.parse(raw); if (j && j.event) { m = j.event; if (j.timestamp) t = String(j.timestamp).slice(11, 19) || t } } catch {}
			return { t, m, k: /^renamed /.test(m) ? 'file' : /(finished|done|success)/i.test(m) ? 'ok' : '' }
		})])
	}
	const tick = useCallback(async () => {
		clearTimeout(poll.current)
		let j
		try {
			j = await api('/api/job?since=' + since.current)
		} catch {
			poll.current = setTimeout(tick, 2000)  // the server is restarting or the network blinked: keep asking (ADR 0008)
			return
		}
		since.current = j.next
		setJob({ state: j.state, path: j.path, queue: j.queue || [], step: j.step || '' })
		addLog(j.lines)
		if (j.state === 'running') {
			if (++ticks.current % 3 === 0 && j.path) await refreshOne(j.path)
			poll.current = setTimeout(tick, 1000)
		} else {
			await load()
			// 'idle' after a run was going: the server restarted and the run died with it
			const kind = j.state === 'failed' ? 'error' : j.state === 'stopped' || j.state === 'idle' ? 'warning' : 'success'
			toast[kind](j.state === 'failed' ? 'Run finished with errors' : j.state === 'stopped' ? 'Run stopped' : j.state === 'idle' ? 'The run was interrupted: the server restarted' : 'Run finished')
		}
	}, [load, refreshOne])

	useEffect(() => {
		(async () => {
			try { const r = await api('/api/settings'); libPath.current = r.output; offerDelete.current = !!r.delete_after_move } catch {}
			const saved = localStorage.getItem('tagwright-area')
			if (saved === 'library') { areaRef.current = 'library'; setArea('library') }
			if (localStorage.getItem('tagwright-view') === 'list') setView('list')
			await load()
			const j = await api('/api/job?since=0')
			since.current = j.next
			setJob({ state: j.state, path: j.path, queue: j.queue || [], step: j.step || '' })
			addLog(j.lines)
			if (j.state === 'running') tick()
		})()
		player.onended = () => setPlaying(null)
		const key = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key === 'k') { e.preventDefault(); openSearch() } }
		document.addEventListener('keydown', key)
		return () => document.removeEventListener('keydown', key)
	}, [])  // eslint-disable-line react-hooks/exhaustive-deps

	const count = (s: string) => albums.filter(x => inFilter(x, s)).length
	const shown = useMemo(() => {
		const s = q.trim().toLowerCase()
		const rows = albums.filter(x => inFilter(x, filter) && (!s || [x.name, x.album, x.artist, x.discogs, x.mbid].some(v => (v || '').toLowerCase().includes(s))))
		return view === 'list' && tableSort ? rows.sort((a, b) => tableCompare(tableSort, a, b)) : rows.sort(SORTS[sort])
	}, [albums, filter, q, sort, view, tableSort])

	const cycleSort = () => { const n = SORT_KEYS[(SORT_KEYS.indexOf(sort) + 1) % SORT_KEYS.length]; setSort(n); toast(`Sorted by ${SORT_NAMES[n]}`) }
	const run = async (step?: string) => {
		if (!a) return
		// An explicit double-click on one step is deliberate; a whole-pipeline rerun of a
		// fixed album asks first (ADR 0130), through the shared dialog below.
		if (!step && isFixedAlbum(a)) { setDlg({ kind: 'run-fixed' }); return }
		try {
			await post('/api/run', { paths: [a.path], ...(step ? { step } : {}) })
			toast.success(step ? `Running ${step.replace(' and ', ' & ')} on ${title(a)}…` : `Running fixes on ${title(a)}…`)
			setJob({ state: 'running', path: a.path, queue: [] }); tick()
		} catch (e: any) { toast.error(e.message) }
	}
	const confirmRunFixed = async () => {
		if (!a || job.state === 'running') return
		setDlg(null)
		try {
			await post('/api/run', { paths: [a.path] })
			toast.success(`Running fixes on ${title(a)}…`)
			setJob({ state: 'running', path: a.path, queue: [] }); tick()
		} catch (e: any) { toast.error(e.message) }
	}
	const move = async () => {
		if (!a) return
		const from = a.path
		setMoving(true)
		try {
			const r = await post('/api/move', { path: from }); addLog(['moved to ' + r.moved_to]); toast.success('Moved to the library'); setSelected(null)
			// the songs are gone from the staging folder; with the setting on, offer to delete what is left of its folder (ADR 0072)
			setDlg(offerDelete.current ? { kind: 'cleanup', path: from } : null)
			await load()
		}
		catch (e: any) { setCerr(e.message) }
		finally { setMoving(false) }
	}
	// Scaling and embedding artwork takes seconds: the fields show a spinner and the Tags and cover step spins meanwhile
	const coverQuery = (type?: number, index?: number) => {
		const q = new URLSearchParams({ path: a!.path })
		if (type !== undefined) q.set('type', String(type))
		if (index !== undefined) q.set('index', String(index))
		if (coverDisc !== undefined) q.set('disc', String(coverDisc))
		return q.toString()
	}
	const applyArtwork = async (url: string, kind: string, type?: number, disc?: number) => {
		// Embed one suggested artwork candidate the owner picked (ADR 0124); busy state like an upload.
		if (!a || coverBusy) return
		const path = a.path
		setCoverBusy(path); setWorking({ path, steps: ['Tags and cover'] })
		try {
			await post('/api/artwork/apply', { path, url, kind, type, disc })
			addLog(['artwork applied from ' + url]); toast.success('Cover updated'); await refreshOne(path); setCoverTick(n => n + 1)
		} catch (e: any) { toast.error(e.message); throw e }
		finally { setCoverBusy(null); setWorking(w => (w?.path === path ? null : w)) }
	}
	const putCover = async (f: File, type?: number, index?: number) => {
		if (!a || coverBusy) return
		const path = a.path
		setCoverBusy(path); setWorking({ path, steps: ['Tags and cover'] })
		try {
			const r = await fetch('/api/cover?' + coverQuery(type, index), { method: 'PUT', body: f })
			if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText)
			addLog(['cover artwork from ' + f.name]); toast.success('Cover updated'); await refreshOne(path); setCoverTick(n => n + 1)
		} catch (e: any) { toast.error(e.message) }
		finally { setCoverBusy(null); setWorking(w => (w?.path === path ? null : w)) }
	}
	const delCover = async (type?: number, index?: number) => {
		if (!a) return
		try {
			const r = await fetch('/api/cover?' + coverQuery(type, index), { method: 'DELETE' })
			if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText)
			setDlg(null); addLog(['cover artwork removed']); toast.success('Cover removed'); await refreshOne(a.path); setCoverTick(n => n + 1)
		} catch (e: any) { setCerr(e.message) }
	}
	const stopPlayback = useCallback(() => {
		player.pause()
		player.removeAttribute('src')
		player.load()
		setPlaying(null)
	}, [])
	// The album that is playing is gone from the list (the watcher moved it, a corrected artist name): its track list is no
	// longer on screen to stop it, so stop here. A renamed file keeps the album, and the Stop button in the top bar remains.
	useEffect(() => {
		if (playing && !albums.some(x => playing.startsWith(x.path + '|'))) stopPlayback()
	}, [albums, playing, stopPlayback])
	const play = (f: TrackFile) => {
		if (!a) return
		const key = a.path + '|' + f.file
		if (playing === key) { player.pause(); setPlaying(null); return }
		player.src = `/api/audio?path=${encodeURIComponent(a.path)}&file=${encodeURIComponent(f.file)}`
		player.play().catch(e => { setPlaying(null); toast.error(e.message) })
		setPlaying(key)
	}
	const done = async (path: string) => { await refreshOne(path); setKreload(n => n + 1) }
	const dk = dlg?.kind
	useEffect(() => {
		if (dk !== 'move' || !a) { setMv(null); return }
		let live = true
		api<MovePreview>('/api/move/preview?path=' + encodeURIComponent(a.path)).then(r => live && setMv(r), e => live && setCerr(e.message))
		return () => { live = false }
	}, [dk, a?.path])  // eslint-disable-line react-hooks/exhaustive-deps

	return (
		<JobRunning.Provider value={job.state === 'running'}>
		<div className="flex h-screen flex-col overflow-hidden bg-[#f1f4f9] text-[14px] text-slate-900">
			<header className="flex min-h-14 w-full flex-wrap items-center gap-x-1 gap-y-1 border-b border-slate-200 bg-[#e9edf3] px-2 py-1.5 sm:px-4 max-[1023px]:justify-between">
				<div className="order-3 hidden items-center gap-2 font-serif text-xl font-semibold tracking-tight min-[1024px]:order-1 min-[1800px]:flex">
					{/* eslint-disable-next-line @next/next/no-img-element */}
					<img src="/static/icon.svg" alt="" className="size-8 shrink-0" />
				</div>
				<div className="relative order-1 flex min-w-0 flex-1 items-center gap-1 max-[1023px]:justify-between min-[1024px]:order-3 min-[1024px]:ml-auto min-[1024px]:flex-none">
				<button role="switch" aria-checked={area === 'library'} aria-label={`Folder: ${area === 'library' ? 'library' : 'staging'}. Tap to switch.`} onClick={() => switchArea(area === 'library' ? 'staging' : 'library')} title={area === 'library' ? 'Showing the library; click for the staging folder' : 'Showing the staging folder; click for the library'} className="flex h-10 shrink-0 items-center gap-1.5 rounded-full border border-slate-300 bg-white px-3 text-[13px] font-medium">
					<FolderOpen className="size-4 shrink-0 text-slate-500" />
					<span className={`relative h-5 w-9 shrink-0 rounded-full transition-colors ${area === 'library' ? 'bg-slate-700' : 'bg-slate-300'}`}>
						<span className={`absolute top-0.5 size-4 rounded-full bg-white shadow transition-all ${area === 'library' ? 'left-[1.125rem]' : 'left-0.5'}`} />
					</span>
					<span className="hidden w-12 text-slate-900 min-[480px]:block">{area === 'library' ? 'Library' : 'Staging'}</span>
				</button>
				<button onClick={async () => { await load('', true); toast.success('Rescanned') }} title="Rescan folder" aria-label="Rescan folder" className="grid size-10 shrink-0 place-items-center rounded-full text-slate-600 hover:bg-white/60"><RefreshCw className="size-4" /></button>
				<div className="flex h-10 shrink-0 items-center gap-0.5 rounded-full border border-slate-300 bg-white p-[2px]" role="group" aria-label="Board view">
					<button onClick={() => chooseView('cards')} aria-pressed={view === 'cards'} title="Card view" aria-label="Card view" className={`grid h-full w-9 place-items-center rounded-full ${view === 'cards' ? 'bg-slate-200 text-slate-900' : 'text-slate-400 hover:text-slate-700'}`}><LayoutGrid className="size-4" /></button>
					<button onClick={() => chooseView('list')} aria-pressed={view === 'list'} title="List view" aria-label="List view" className={`grid h-full w-9 place-items-center rounded-full ${view === 'list' ? 'bg-slate-200 text-slate-900' : 'text-slate-400 hover:text-slate-700'}`}><List className="size-4" /></button>
				</div>
				<button onClick={openSearch} title="Search albums, artists, IDs (⌘K)" aria-label="Search" className={`${searchOpen || q ? 'hidden' : 'grid min-[1800px]:hidden'} size-10 shrink-0 place-items-center rounded-full border border-slate-300 bg-white text-slate-600 hover:text-slate-900`}><Search className="size-4" /></button>
				<div className={`w-72 min-w-20 shrink ${searchOpen || q ? 'absolute inset-y-0 right-0 z-20 flex items-center min-[1800px]:static' : 'hidden min-[1800px]:block'}`}>
					<div className="relative w-full" onBlur={e => { if (!q && !e.currentTarget.contains(e.relatedTarget as Node)) setSearchOpen(false) }}>
					<Search className="pointer-events-none absolute left-3 top-2.5 z-10 size-4 text-slate-400" />
					<Input ref={searchRef} type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Search" title="Search albums, artists, IDs (⌘K)" className="h-9 rounded-full border-slate-300 bg-white pl-9 pr-8" />
					</div>
				</div>
				</div>
				<div className="order-2 ml-auto flex h-10 min-w-0 items-center gap-2 text-[15px] min-[1024px]:order-4 min-[1024px]:ml-1 min-[1024px]:h-full min-[1024px]:w-[600px] min-[1024px]:flex-none min-[1024px]:shrink-0 min-[1024px]:border-l min-[1024px]:px-4 2xl:w-[720px]">
					<span className="hidden min-[1024px]:contents"><LibraryIndicator st={lib.st} open={() => setDlg({ kind: 'library' })} /></span>
					<div className="hidden h-8 w-px shrink-0 bg-slate-300 min-[1024px]:block" />
					<span className="relative grid size-10 shrink-0 place-items-center" title={job.state === 'running' ? 'Pipeline running' : job.state === 'failed' ? 'Last run failed' : job.state === 'stopped' ? 'Last run stopped' : 'Pipeline idle'}>
						<span className={`size-2.5 rounded-full ${job.state === 'running' ? 'animate-pulse bg-sky-500' : job.state === 'failed' ? 'bg-rose-500' : job.state === 'stopped' ? 'bg-amber-500' : 'bg-emerald-500'}`} />
					</span>
					<div className="min-w-0 flex-1 leading-tight max-[480px]:hidden min-[1024px]:block">
						<div className="font-medium">Pipeline</div>
						<div className="truncate text-slate-500">
							{job.state === 'running' ? `Running: ${title(albums.find(x => x.path === job.path) || ({ name: '…' } as Album))}${job.queue.length ? ` (+${job.queue.length} queued)` : ''}` : job.state === 'failed' ? 'Last run failed' : job.state === 'stopped' ? 'Last run stopped' : 'Idle'}
						</div>
					</div>
					{job.state === 'running' && <Button variant="outline" className="h-10 rounded-full border-rose-300 px-4 text-[15px] text-rose-600" onClick={async () => { try { await post('/api/stop', {}); toast.warning('Stopping…') } catch (e: any) { toast.error(e.message) } }}>Stop</Button>}
					{playing && (
						<button onClick={stopPlayback} title="Stop playback" aria-label="Stop playback" className="flex h-10 shrink-0 items-center gap-2 rounded-full border border-yellow-400 bg-yellow-100 px-3 text-[15px] text-slate-800 hover:bg-yellow-200">
							<span className="flex h-4 items-center gap-0.5">{[0, 0.25, 0.5, 0.15].map(d => <i key={d} className="eq-bar block w-0.5 rounded-sm bg-slate-900" style={{ animationDelay: `${d}s` }} />)}</span>
							<Square className="size-3.5 fill-current" />Stop
						</button>
					)}
					<button onClick={() => setDlg({ kind: 'settings' })} title="Settings" aria-label="Settings" className="grid size-10 shrink-0 place-items-center rounded-full text-slate-600 hover:bg-white/60"><Settings className="size-5" /></button>
				</div>
				<nav className="relative order-5 flex min-w-0 basis-full items-center gap-1 overflow-x-auto pb-0.5 [mask-image:linear-gradient(to_right,black_calc(100%-2rem),transparent)] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden min-[1024px]:order-2 min-[1024px]:ml-0 min-[1024px]:basis-auto min-[1024px]:[mask-image:none]">
					{FILTERS.map(f => (
						<button key={f.id} onClick={() => { if (filter === f.id) cycleSort(); else setFilter(f.id); setTableSort(null) }} title={filter === f.id ? `Sorted by ${SORT_NAMES[sort]}; click again to change` : undefined} className={`flex h-10 shrink-0 items-center gap-1 whitespace-nowrap rounded-full px-3 text-[13px] font-medium min-[1024px]:h-9 min-[1024px]:px-2 ${filter === f.id ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:bg-white/60'}`}>
						{f.label}<span className="font-normal text-slate-400">{count(f.id)}</span>
					</button>
				))}
				</nav>
			</header>
			<div className="flex min-h-0 flex-1">
			<main className={`min-w-0 flex-1 overflow-auto ${view === 'cards' ? 'p-3 sm:p-8' : ''}`}>
				{shown.length ? (
					view === 'cards' ? (
					<div className="grid grid-cols-[repeat(auto-fill,minmax(240px,1fr))] items-start gap-5">
						{shown.map(x => {
							const ly = x.lyrics ?? { synced: 0, plain: 0, instrumental: 0, missing: 0 }
							return (
								<div key={x.path} onClick={() => setSelected(x.path)} className={`cursor-pointer overflow-hidden rounded-2xl border transition hover:-translate-y-0.5 hover:shadow-md ${TONE[x.status]} ${x.path === selected ? 'ring-2 ring-slate-800' : ''}`}>
									<div className="relative aspect-square">
										<CoverImg a={x} className="size-full" />
										<Pill className={`absolute left-3 top-3 shadow ${BADGE[x.status]}`}>{x.status === 'ready' && x.missing?.some(m => !m.optional) ? x.missing.filter(m => !m.optional)[0].label + (x.missing.filter(m => !m.optional).length > 1 ? ` +${x.missing.filter(m => !m.optional).length - 1}` : '') : STATUS[x.status]}</Pill>
										{playing?.startsWith(x.path + '|') && (
											<span title="Playing" className="absolute right-3 top-3 flex h-5 items-center gap-0.5 rounded-full bg-yellow-400 px-2.5 shadow">
												{[0, 0.25, 0.5, 0.15].map(d => <i key={d} className="eq-bar block w-0.5 rounded-sm bg-slate-900" style={{ animationDelay: `${d}s` }} />)}
											</span>
										)}
									</div>
									<div className="space-y-1 p-4">
										<div className="flex min-w-0 items-center gap-1"><h3 className="truncate font-semibold leading-snug">{title(x)}</h3><CopyBtn text={title(x)} /></div>
										<div className="flex min-w-0 items-center gap-1 text-[13px] text-slate-600"><p className="truncate">{x.artist || 'No artist'}{x.year ? ' · ' + x.year : ''}</p>{x.artist && <CopyBtn text={x.artist} />}</div>
										<p className="truncate text-xs text-slate-500">{x.edition || ' '}</p>
										<div className="mt-1 flex min-h-5 flex-nowrap items-center gap-1.5 overflow-hidden">
											{x.discogs && <IdBadge l="D" v={x.discogs} />}
											{x.mbid && <IdBadge l="MB" v={x.mbid} />}
										</div>
										<div className="flex min-h-5 flex-nowrap items-center gap-1.5 overflow-hidden">
											{x.dr && <Pill className="bg-white/70 text-emerald-800">DR{x.dr}</Pill>}
											{ly.synced > 0 && <Pill className="bg-emerald-500 text-white">LRC {ly.synced}</Pill>}
											{ly.plain > 0 && <Pill className="bg-amber-400 text-amber-950">TXT {ly.plain}</Pill>}
										</div>
										{!!x.missing?.length && (
											<div className="flex min-h-5 flex-wrap items-center gap-1.5">
												{x.missing.map(m => <Pill key={m.step} title={`${m.count} of ${m.of} tracks: ${m.tracks.slice(0, 5).join(', ')}${m.tracks.length > 5 ? ', …' : ''}`} className={m.optional ? 'bg-sky-100 text-sky-700 ring-1 ring-sky-200' : 'bg-rose-100 text-rose-700 ring-1 ring-rose-200'}>{m.label} {m.count}</Pill>)}
											</div>
										)}
										<div className="mt-2 flex items-center gap-2">
											<Progress value={(x.steps_done / 6) * 100} className="h-1.5 flex-1 bg-white/70" />
											<span className="text-xs tabular-nums text-slate-500">{x.steps_done}/6</span>
										</div>
									</div>
								</div>
							)
						})}
					</div>
				) : (
					<>
						<div className="sticky top-0 z-[5] h-6 bg-[#f1f4f9]" />{/* opaque strip above the sticky title row (ADR 0088) */}
						<AlbumList albums={shown} selected={selected} onSelect={setSelected} sort={tableSort} onSort={setTableSort} />
					</>
				)
			) : loading ? (
					<div aria-busy="true">
						<p className="mb-5 flex items-center gap-2 text-slate-500"><RefreshCw className="size-4 animate-spin" />Scanning albums…</p>
						<div className="grid grid-cols-[repeat(auto-fill,minmax(240px,1fr))] items-start gap-5">
							{Array.from({ length: 6 }, (_, i) => (
								<div key={i} className="overflow-hidden rounded-2xl border border-slate-200 bg-white/60">
									<Skeleton className="aspect-square rounded-none bg-slate-200/80" />
									<div className="space-y-2 p-3">
										<Skeleton className="h-4 w-3/4 bg-slate-200/80" />
										<Skeleton className="h-3 w-1/2 bg-slate-200/80" />
										<Skeleton className="h-3 w-2/3 bg-slate-200/80" />
									</div>
								</div>
							))}
						</div>
					</div>
				) : <div className="py-16 text-center text-slate-500">{q.trim() ? `No albums match “${q.trim()}”.` : 'No albums match.'}</div>}
			</main>
			<aside className={`${a ? 'fixed inset-0 z-40 shadow-2xl' : 'hidden'} overflow-y-auto border-l bg-white lg:static lg:block lg:w-[600px] lg:shrink-0 lg:shadow-none 2xl:w-[720px]`}>
				{a ? (
					<>
					<div className="sticky top-0 z-10 flex items-center gap-2 border-b bg-white px-3 py-2 lg:hidden">
						<button onClick={() => setSelected(null)} className="flex h-11 shrink-0 items-center rounded-full border border-slate-300 px-4 text-sm font-medium">← Albums</button>
						<span className="min-w-0 flex-1 truncate text-sm font-medium">{title(a)}</span>
					</div>
					<Inspector key={a.path} a={a} job={job} working={working?.path === a.path ? working.steps : undefined} log={log} inLibrary={area === 'library'} refresh={() => refreshOne(a.path)} run={run} move={() => { setCerr(''); setDlg({ kind: 'move' }) }}
						openEditor={tab => setTagTab(tab)} openAlbum={() => setDlg({ kind: 'album' })} openDiscogs={() => setDlg({ kind: 'discogs' })} openMb={() => setDlg({ kind: 'mb' })} openIdentify={() => setDlg({ kind: 'identify' })}
						openLyrics={file => setDlg({ kind: 'lyrics', file, path: a.path })} playing={playing} play={play} delCover={() => { setCerr(''); setDlg({ kind: 'cover' }) }} delArtwork={delCover} putCover={putCover} applyArtwork={applyArtwork} coverBusy={coverBusy === a.path} coverTick={coverTick} coverDisc={coverDisc} setCoverDisc={d => setDiscSel(d === undefined ? null : { path: a.path, disc: d })} />
					</>
				) : <div className="p-6 text-slate-500">Select an album.</div>}
			</aside>
			</div>

			<CoverDelete open={dk === 'cover'} onClose={() => setDlg(null)} onOk={() => delCover()} err={cerr} disc={coverDisc} />
			<AlbumEdit a={dk === 'album' ? a : null} onClose={() => setDlg(null)} done={done} />
			<TagEditor a={tagTab ? a : null} tab={tagTab || 'album'} reload={kreload} onClose={() => setTagTab(null)} done={done} begin={(path, steps) => { setWorking({ path, steps }); return () => setWorking(w => (w?.path === path ? null : w)) }}
				openLyrics={(path, file) => setDlg({ kind: 'lyrics', path, file })} openDiscogs={() => setDlg({ kind: 'discogs' })} openMb={() => setDlg({ kind: 'mb' })} openIdentify={() => setDlg({ kind: 'identify' })} />
			<LyricsEdit target={dk === 'lyrics' && dlg?.path ? { path: dlg.path, file: dlg.file! } : null} onClose={() => setDlg(null)} done={refreshOne} />
			<Shell open={dk === 'move'} onClose={() => setDlg(null)} title="Move to the library?" wide="sm:max-w-[40rem]" err={cerr} save={move} saveLabel={moving ? 'Moving…' : 'Move'} saveDisabled={!mv?.can_move || moving} danger={moving}>
				{!mv ? <p className="text-sm text-slate-500">Checking…</p> : (
					<div className="space-y-2 text-sm">
						<p>&ldquo;{a ? title(a) : ''}&rdquo; moves {mv.files.length} track{mv.files.length === 1 ? '' : 's'} into the library, each to its place from the layout in Settings.</p>
						<div className="grid grid-cols-[5.5rem_1fr] gap-x-2 gap-y-1 text-xs">
							<span className="text-slate-500">Library</span><span className="break-all font-mono">{mv.library}/</span>
							<span className="text-slate-500">Album folder</span><span className="break-all font-mono">{mv.album_dir || '—'}/</span>
							<span className="text-slate-500">File names</span>
							<ul className="max-h-48 space-y-0.5 overflow-y-auto font-mono">
								{mv.files.map(f => <li key={f.from} className={`break-all ${f.exists ? 'text-rose-600' : ''}`}>{f.name}{f.exists ? '  (already exists)' : ''}</li>)}
							</ul>
							{mv.artwork.length > 0 && <>
								<span className="text-slate-500">Cover files</span>
								<ul className="space-y-0.5 font-mono">{mv.artwork.map(n => <li key={n} className="break-all">{n}</li>)}</ul>
							</>}
						</div>
						<p className="text-xs text-slate-500">{mv.stays}</p>
						{mv.problems.length > 0 && <ul className="space-y-0.5 text-xs text-rose-600">{mv.problems.map(x => <li key={x} className="break-all">{x}</li>)}</ul>}
					</div>
				)}
			</Shell>
			<DiscogsDialog a={dk === 'discogs' ? a : null} onClose={() => setDlg(null)} done={done} openIdentify={() => setDlg({ kind: 'identify' })} />
			<MbDialog a={dk === 'mb' ? a : null} onClose={() => setDlg(null)} done={done} openIdentify={() => setDlg({ kind: 'identify' })} />
			<IdentifyDialog a={dk === 'identify' ? a : null} onClose={() => setDlg(null)} done={done} />
			{dk === 'run-fixed' && a && (
				<RunFixesDialog album={a} running={job.state === 'running'} onClose={() => setDlg(null)} onCancel={() => setDlg(null)} onConfirm={() => void confirmRunFixed()} />
			)}
			<LibraryDialog open={dk === 'library'} onClose={() => setDlg(null)} st={lib.st} reload={lib.reload} />
			<SettingsDialog open={dk === 'settings'} onClose={() => setDlg(null)} saved={async () => { setSelected(null); try { const r = await api('/api/settings'); libPath.current = r.output; offerDelete.current = !!r.delete_after_move } catch {} load('') }} />
			<CleanupDialog path={dk === 'cleanup' ? dlg?.path ?? null : null} onClose={() => setDlg(null)} done={() => void load()} />
		</div>
		</JobRunning.Provider>
	)
}
