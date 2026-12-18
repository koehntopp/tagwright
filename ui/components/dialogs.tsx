'use client'

import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { Pencil } from 'lucide-react'
import { toast } from 'sonner'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Textarea } from '@/components/ui/textarea'
import { Album, api, fmtBytes, mmss, post } from '@/lib/api'
import { CopyBtn, IdBadge, searchQuery } from '@/components/inspector'
import { TrackTable } from '@/components/track-table'
import { LibraryTab } from '@/components/library'

type Shell = { open: boolean; onClose: () => void; title: React.ReactNode; wide?: string; err?: string; save?: () => void; saveLabel?: string; saveDisabled?: boolean; danger?: boolean; cancelLabel?: string; children: React.ReactNode; header?: React.ReactNode; dirty?: boolean }
// True while a job runs; lets a dialog drop a stale 'a job is running' error once the job is over.
export const JobRunning = createContext(false)

export function Shell({ open, onClose, title, wide = 'sm:max-w-[40rem]', err, save, saveLabel = 'Save', saveDisabled, danger, cancelLabel = 'Cancel', children, header, dirty }: Shell) {
	const running = useContext(JobRunning)
	if (err === 'a job is running' && !running) err = ''
	return (
		<Dialog open={open} onOpenChange={o => !o && onClose()}>
			<DialogContent className={`${wide} grid-cols-[minmax(0,1fr)] gap-0 rounded-2xl`}>
				<DialogHeader className="min-w-0 flex-row items-center gap-3">
					<DialogTitle className="text-lg">{title}</DialogTitle>
					{header}
				</DialogHeader>
				<div className="mt-3">{children}</div>
				{err && <p className="mt-2 text-sm text-rose-600">{err}</p>}
				<DialogFooter className="mt-4">
					{dirty && <span className="mr-auto self-center text-sm font-medium text-amber-600">Unsaved changes: Save keeps them, Cancel discards them.</span>}
					<Button variant="outline" size="sm" onClick={onClose}>{cancelLabel}</Button>
					{save && <Button size="sm" className={`${danger ? 'bg-rose-600 text-white hover:bg-rose-700' : 'bg-slate-800 text-white hover:bg-slate-700'} ${dirty ? 'ring-2 ring-amber-400 ring-offset-2' : ''}`} disabled={saveDisabled} onClick={save}>{saveLabel}</Button>}
				</DialogFooter>
			</DialogContent>
		</Dialog>
	)
}

const Small = ({ children }: { children: React.ReactNode }) => <p className="text-[11px] leading-snug text-slate-500">{children}</p>
const Warn = ({ children }: { children: React.ReactNode }) => <p className="text-[11px] leading-snug font-medium text-amber-600">{children}</p>
const Field = ({ label, help, children }: { label: string; help?: string; children: React.ReactNode }) => (
	<div className="space-y-1">
		<div className="text-sm font-medium">{label}</div>
		{children}
		{help && <p className="text-xs text-slate-500">{help}</p>}
	</div>
)

export function CoverDelete({ open, onClose, onOk, err, disc }: { open: boolean; onClose: () => void; onOk: () => void; err: string; disc?: number }) {
	return (
		<Shell open={open} onClose={onClose} title="Remove cover?" wide="sm:max-w-[24rem]" err={err} save={onOk} saveLabel="Remove cover">
			<p className="text-sm">{disc !== undefined ? `The embedded cover is removed from the files of disc ${disc}; the other discs keep theirs.` : 'The embedded cover is removed from every file of this album, and a cover.jpg or folder image in the album folder is deleted.'}</p>
		</Shell>
	)
}

export function AlbumEdit({ a, onClose, done }: { a: Album | null; onClose: () => void; done: (path: string) => void }) {
	const [artist, setArtist] = useState(''), [name, setName] = useState(''), [err, setErr] = useState('')
	useEffect(() => { if (a) { setArtist(a.artist_override || a.artist); setName(a.title_override || a.album); setErr('') } }, [a?.path])  // eslint-disable-line react-hooks/exhaustive-deps  -- by path: a refresh of the album must not overwrite what is being typed
	if (!a) return null
	const save = async () => {
		const ar = artist.trim(), ti = name.trim()
		try {
			await post('/api/overrides', { path: a.path, artist: ar === a.artist && !a.artist_override ? '' : ar, title: ti === a.album && !a.title_override ? '' : ti })
			toast.success('Album saved'); onClose(); done(a.path)
		} catch (e: any) { setErr(e.message) }
	}
	return (
		<Shell open onClose={onClose} title="Edit album" err={err} save={save}>
			<div className="space-y-3">
				<Field label="Album artist" help="Saved as ALBUM_ARTIST_OVERRIDE and used instead of the Discogs artist. Empty removes the override and restores the Discogs artist.">
					<div className="flex items-center gap-1"><Input value={artist} onChange={e => setArtist(e.target.value)} /><CopyBtn text={artist} /></div>
				</Field>
				<Field label="Album title" help="Saved as ALBUM_TITLE_OVERRIDE and used instead of the Discogs title. Empty removes the override and restores the Discogs master title.">
					<div className="flex items-center gap-1"><Input value={name} onChange={e => setName(e.target.value)} /><CopyBtn text={name} /></div>
				</Field>
			</div>
		</Shell>
	)
}

export function SettingsDialog({ open, onClose, saved }: { open: boolean; onClose: () => void; saved: () => void }) {
	const [s, setS] = useState<any>(null), [f, setF] = useState<any>({}), [lib, setLib] = useState<any>(null), [err, setErr] = useState(''), [tab, setTab] = useState('general')
	useEffect(() => {
		if (!open) return
		api('/api/settings').then(r => { setS(r); setLib(r.library); setF({ min_cover: r.min_cover, max_cover: r.max_cover, delete_after_move: !!r.delete_after_move, discogs_api_key: '' }); setErr(''); setTab('general') }, e => toast.error(e.message))
	}, [open])
	const save = async () => {
		try {
			await post('/api/settings', { ...f, library: { apply: lib.apply, cooldown: +lib.cooldown, interval: +lib.interval, sweep_hours: lib.sweep_hours, template: lib.template } })
			toast.success('Settings saved'); onClose(); saved()
		} catch (e: any) { setErr(e.message) }
	}
	const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value })
	return (
		<Shell open={open && !!s} onClose={onClose} title="Settings" wide={tab === 'library' ? 'sm:max-w-[56rem]' : 'sm:max-w-[48rem]'} err={err} save={save}
			header={<Tabs value={tab} onValueChange={setTab} className="ml-auto mr-8"><TabsList><TabsTrigger value="general">General</TabsTrigger><TabsTrigger value="library">Library</TabsTrigger></TabsList></Tabs>}>
			{s && tab === 'general' && (
				<div className="space-y-3">
					<Field label="Staging folder" help="Albums to fix are read from here. Set with STAGING_FOLDER."><div className="rounded-md border bg-muted/40 px-3 py-2 font-mono text-sm">{s.input_source || s.input}</div></Field>
					<Field label="Library folder" help="Fixed albums are placed here in the library layout, and a watcher keeps this folder in that layout (see the Library tab). Set with LIBRARY_FOLDER."><div className="rounded-md border bg-muted/40 px-3 py-2 font-mono text-sm">{s.output_source || s.output}</div></Field>
					<Field label="Minimum cover size (pixels)" help="An album whose cover is smaller than this on either side, or has none, cannot be moved to the library. 0 turns the check off."><Input type="number" min={0} max={20000} step={50} className="w-40 font-mono" value={f.min_cover} onChange={set('min_cover')} /></Field>
					<Field label="Maximum cover size (pixels)" help="A cover larger than this on either side is scaled down to it: when you upload or fetch one, and by Run fixes. Default 1500."><Input type="number" min={100} max={20000} step={50} className="w-40 font-mono" value={f.max_cover} onChange={set('max_cover')} /></Field>
					<label className="flex items-start gap-2 text-sm">
						<input type="checkbox" className="mt-1" checked={!!f.delete_after_move} onChange={e => setF({ ...f, delete_after_move: e.target.checked })} />
						<span><span className="font-medium">Offer to delete the album's folder after a move</span><span className="block text-xs text-slate-500">After all songs of an album have moved to the library, a dialog lists what is left in its folder of the staging folder (cover, logs, scans) with the sizes, and deletes the folder only when you press Delete.</span></span>
					</label>
					<Field label="Discogs API key" help="Leave blank to keep the stored key."><Input type="password" className="font-mono" placeholder={s.discogs_api_key_hint || 'Not set'} value={f.discogs_api_key} onChange={set('discogs_api_key')} /></Field>
				</div>
			)}
			{s && tab === 'library' && lib && <LibraryTab lib={lib} setLib={setLib} />}
		</Shell>
	)
}

const MARK = { instr: '[00:00.00] [Instrumental]', intro: '[00:00.00](Spoken Intro)' }
export function LyricsEdit({ target, onClose, done }: { target: { path: string; file: string } | null; onClose: () => void; done: (path: string) => void }) {
	const [t, setT] = useState<any>(null), [title, setTitle] = useState(''), [artist, setArtist] = useState(''), [text, setText] = useState('')
	const [res, setRes] = useState<any[] | string | null>(null), [used, setUsed] = useState(-1), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
	useEffect(() => {
		if (!target) return
		setRes(null); setUsed(-1); setErr('')
		api(`/api/track?path=${encodeURIComponent(target.path)}&file=${encodeURIComponent(target.file)}`).then(r => { setT(r); setTitle(r.title); setArtist(r.artist); setText(r.lyrics) }, e => { toast.error(e.message); onClose() })
	}, [target?.path, target?.file])  // eslint-disable-line react-hooks/exhaustive-deps  -- by value: the parent builds a new target object on every render (the library status polls every 3 s)
	if (!target || !t) return null
	const synced = /^\s*\[\d+:\d+(\.\d+)?\]/m.test(text), n = text.trim() ? text.replace(/\n+$/, '').split('\n').length : 0
	const near = (x: any) => Math.abs(x.duration - t.length)
	const search = async () => {
		setBusy(true); setRes('Searching lrclib.net...')
		try {
			let r: any[] = await api('/api/lrclib/search?' + new URLSearchParams({ title, artist }))
			if (t.length) r = r.sort((a, b) => near(a) - near(b))
			setRes(r); setUsed(-1)
		} catch (e: any) { setRes('!' + e.message) }
		setBusy(false)
	}
	const save = async () => {
		try { const d = await post('/api/track', { path: target.path, file: target.file, lyrics: text }); toast.success('Track saved'); onClose(); done(target.path); void d }
		catch (e: any) { setErr(e.message) }
	}
	const onEnter = (e: React.KeyboardEvent) => { if (e.key === 'Enter') { e.preventDefault(); search() } }
	return (
		<Shell open onClose={onClose} wide="sm:max-w-[72rem]" title="Edit lyrics" err={err} save={save}
			header={<div className="min-w-0 truncate font-mono text-xs text-slate-500">{target.file} {t.length ? <Badge variant="secondary" className="ml-1">{mmss(t.length)}</Badge> : null}</div>}>
			<div className="flex items-center gap-2 rounded-xl bg-slate-100 p-2">
				<Input className="h-8 flex-1" value={title} onChange={e => setTitle(e.target.value)} onKeyDown={onEnter} placeholder="title to search for" />
				<Input className="h-8 flex-1" value={artist} onChange={e => setArtist(e.target.value)} onKeyDown={onEnter} placeholder="artist to search for" />
				<Button size="sm" className="bg-slate-800 text-white hover:bg-slate-700" disabled={busy} onClick={search} title="Search lrclib.net with this title and artist (not saved)">
					{/* eslint-disable-next-line @next/next/no-img-element */}
					<img src="/static/lrclib.ico" alt="" className="size-3.5" />Search lrclib.net
				</Button>
			</div>
			<div className="mb-1 mt-4 flex items-center gap-2">
				<span className="text-sm font-medium">Lyrics</span>
				<span className={`w-16 rounded-full px-2 text-center text-xs font-medium ${!n ? 'bg-slate-200' : synced ? 'bg-emerald-500 text-white' : 'bg-amber-400'}`}>{!n ? 'Empty' : synced ? 'LRC' : 'TXT'}</span>
				<span className="text-xs text-slate-500">{n ? `${n} line${n > 1 ? 's' : ''}` : ''}</span>
				<div className="ml-auto flex gap-2">
					<Button size="xs" variant="ghost" onClick={() => setText(MARK.instr)}>Instrumental</Button>
					<Button size="xs" variant="ghost" onClick={() => setText(MARK.intro)}>Spoken Intro</Button>
				</div>
			</div>
			<div className="flex items-stretch gap-3">
				<Textarea value={text} onChange={e => setText(e.target.value)} spellCheck={false} className="h-[60vh] min-h-72 min-w-0 flex-1 font-mono text-xs leading-relaxed" placeholder="Plain text (TXT) or synced [mm:ss.xx] lines (LRC). Empty removes the lyrics." />
				{res && (
					<div className="h-[60vh] min-h-72 w-[26rem] shrink-0 divide-y overflow-y-auto rounded-lg border text-xs">
						{typeof res === 'string' ? <div className={`p-3 ${res[0] === '!' ? 'text-rose-600' : 'text-slate-500'}`}>{res.replace(/^!/, '')}</div>
							: !res.length ? <div className="p-3 text-slate-500">No results.</div> : (
								<>
									<div className="sticky top-0 z-10 bg-slate-100 px-2 py-1 font-medium text-slate-600">{res.length} result{res.length > 1 ? 's' : ''} on lrclib.net</div>
									{res.map((x, i) => (
										<div key={i} className={`p-2 ${t.length && near(x) <= 3 ? 'bg-emerald-50' : 'hover:bg-slate-50'} ${used === i ? 'ring-2 ring-inset ring-slate-400' : ''}`}>
											<div className="flex items-center gap-2">
												<Badge variant="secondary" className="w-10 shrink-0 justify-center">{mmss(x.duration)}</Badge>
												<div className="min-w-0 flex-1"><div className="truncate font-medium">{x.artist} - {x.title}</div><div className="truncate text-slate-500">{x.album}</div></div>
											</div>
											<div className="mt-1 flex justify-end gap-1">
												{x.synced && <Button size="xs" className="bg-emerald-500 text-white hover:bg-emerald-600" onClick={() => { setText(x.synced); setUsed(i) }}>LRC</Button>}
												{x.plain && <Button size="xs" className="bg-amber-400 text-amber-950 hover:bg-amber-500" onClick={() => { setText(x.plain); setUsed(i) }}>TXT</Button>}
												{x.instrumental && <Button size="xs" variant="outline" onClick={() => { setText(MARK.instr); setUsed(i) }}>Instrumental</Button>}
											</div>
										</div>
									))}
								</>
							)}
					</div>
				)}
			</div>
			<p className="mt-2 text-xs text-slate-500">Title and artist are only used for the search and are not saved (change them in the Tag Editor).</p>
		</Shell>
	)
}

const KTRACK: [string, string, string][] = [['disc', 'Disc', 'w-14'], ['track', 'Track', 'w-14'], ['title', 'Title', 'min-w-40'], ['artist', 'Artist', 'min-w-32'], ['subtitle', 'Disc subtitle', 'min-w-28']]

export function TagEditor({ a, tab, reload, onClose, done, begin, openLyrics, openDiscogs, openMb }: {
	a: Album | null; tab: string; reload: number; onClose: () => void; done: (path: string) => void
	begin: (path: string, steps: string[]) => () => void  // marks pipeline steps as working while the save runs; returns the end call
	openLyrics: (path: string, file: string) => void; openDiscogs: () => void; openMb: () => void
}) {
	const [d, setD] = useState<any>(null), [fields, setFields] = useState<Record<string, string>>({}), [tracks, setTracks] = useState<any[]>([]), [t, setT] = useState('album'), [err, setErr] = useState('')
	const [mbSort, setMbSort] = useState('')  // the MusicBrainz sort name of the album artist (ADR 0112)
	const [mbState, setMbState] = useState<'' | 'loading' | 'failed'>(''), [mbTry, setMbTry] = useState(0)
	// The files are read again while the editor is open when any save finishes (also another album's) or the watcher
	// moves this album. Unsaved edits survive that reload: only Save or Cancel ends them (ADR 0117).
	const now = useRef({ d, fields, tracks }), seen = useRef({ open: false, reload })
	now.current = { d, fields, tracks }
	useEffect(() => {
		if (!a) { seen.current.open = false; return }
		const keep = seen.current.open && seen.current.reload !== reload  // a reload, not a new opening
		seen.current = { open: true, reload }
		let live = true
		api('/api/tags?path=' + encodeURIComponent(a.path)).then(r => {
			if (!live) return
			const fresh = { ...r.fields }, list = r.tracks.map((x: any) => ({ ...x })), old = now.current
			if (keep && old.d) {
				Object.keys(old.fields).forEach(k => { if (old.fields[k].trim() !== (old.d.fields[k] ?? '')) fresh[k] = old.fields[k] })
				list.forEach((x: any, i: number) => {
					const mine = old.tracks.find((y: any) => y.file === x.file), was = old.d.tracks.find((y: any) => y.file === x.file)
					if (mine && was && KTRACK.some(([k]) => mine[k] !== was[k])) list[i] = { ...x, ...Object.fromEntries(KTRACK.map(([k]) => [k, mine[k]])) }
				})
			}
			setD(r); setFields(fresh); setTracks(list); setErr('')
		}, e => { toast.error(e.message); onClose() })
		return () => { live = false }
	}, [a?.path, reload])  // eslint-disable-line react-hooks/exhaustive-deps
	const savedMbid = d?.fields?.MUSICBRAINZ_ALBUMID ?? ''
	useEffect(() => {  // the sort name from the light, remembered lookup (ADR 0117); filled when empty, written on Save
		setMbSort(''); setMbState('')
		if (!savedMbid) return
		let live = true
		setMbState('loading')
		api<{ artist_sort: string }>('/api/musicbrainz/sort?id=' + encodeURIComponent(savedMbid)).then(m => {
			if (!live) return
			setMbState('')
			if (!m.artist_sort) return
			setMbSort(m.artist_sort)
			setFields(f => f.ALBUMARTISTSORT?.trim() ? f : { ...f, ALBUMARTISTSORT: m.artist_sort })
		}, () => { if (live) setMbState('failed') })
		return () => { live = false }
	}, [d, savedMbid, mbTry])  // after every load of the files (each opening, the same album too: the dialog stays mounted), so the fill is not overwritten by the load
	useEffect(() => { setT(tab) }, [tab, a?.path])
	if (!a || !d) return null
	const changed: Record<string, string> = {}, edited: any[] = []
	Object.keys(fields).forEach(k => { if (fields[k].trim() !== (d.fields[k] ?? '')) changed[k] = fields[k] })
	tracks.forEach(x => { const o = d.tracks.find((y: any) => y.file === x.file); if (o && KTRACK.some(([k]) => x[k] !== o[k])) edited.push(x) })
	const dirty = Object.keys(changed).length > 0 || edited.length > 0  // the footer says so (ADR 0117)
	const save = async () => {
		// Sort Album Artist is album-wide: when some tracks lack it, Save writes the shown value to every file, also unedited
		if (fields.ALBUMARTISTSORT?.trim() && a.missing?.some(m => m.label === 'No sort artist')) changed.ALBUMARTISTSORT = fields.ALBUMARTISTSORT
		if (!Object.keys(changed).length && !edited.length) return onClose()
		if (edited.some(x => !['title', 'disc', 'track'].every(k => String(x[k]).trim()))) return setErr('Title, disc and track must not be empty.')
		// The dialog closes at once; the step circles of the inspector spin until the server answers (a format or
		// edition edit rewrites the Discogs tags, ADR 0049, and every save renames the files)
		const end = begin(a.path, ['ALBUM_FORMAT', 'ALBUM_EDITION'].some(k => k in changed) ? ['Tags and cover', 'Filenames'] : ['Filenames'])
		onClose()
		try { await post('/api/tags', { path: a.path, fields: changed, tracks: edited }); toast.success('Tags saved'); done(a.path) }
		catch (e: any) { toast.error(e.message) }
		finally { end() }
	}
	const mbid = fields.MUSICBRAINZ_ALBUMID
	const dval = (k: string) => d.discogs.find((r: any) => r.key === k)?.value ?? ''
	const discogsTitle = dval('ALBUM_MASTER_TITLE') || dval('ALBUM_RELEASE_TITLE')
	return (
		<Shell open onClose={onClose} wide="sm:max-w-[72rem]" title="Tag editor" err={err} save={save} dirty={dirty}
			header={
				<Tabs value={t} onValueChange={setT} className="ml-auto mr-8">
					<TabsList><TabsTrigger value="album">Album</TabsTrigger><TabsTrigger value="tracks">Tracks</TabsTrigger><TabsTrigger value="discogs">Discogs</TabsTrigger><TabsTrigger value="musicbrainz">MusicBrainz</TabsTrigger><TabsTrigger value="other">Other</TabsTrigger></TabsList>
				</Tabs>
			}>
			<div className="max-h-[62vh] overflow-y-auto pr-1">
				{t === 'album' && (
					<div className="space-y-4">
						<div className="grid grid-cols-2 gap-x-6 gap-y-4">
							<Field label="Album Artist Override">
								<Input value={fields.ALBUM_ARTIST_OVERRIDE ?? ''} onChange={e => setFields({ ...fields, ALBUM_ARTIST_OVERRIDE: e.target.value })} />
								{d.discogs_id && d.album_artist && <Small>ALBUM ARTIST: {d.album_artist}</Small>}
							</Field>
							<Field label="Album Title Override">
								<Input value={fields.ALBUM_TITLE_OVERRIDE ?? ''} onChange={e => setFields({ ...fields, ALBUM_TITLE_OVERRIDE: e.target.value })} />
								{d.discogs_id && discogsTitle && <Small>ALBUM TITLE: {discogsTitle}</Small>}
							</Field>
							<Field label="Sort Album Artist">
								<Input value={fields.ALBUMARTISTSORT ?? ''} onChange={e => setFields({ ...fields, ALBUMARTISTSORT: e.target.value })} />
								{(() => {
									const v = (fields.ALBUMARTISTSORT ?? '').trim()
									if (!v && mbState === 'loading') return <Small>Looking up the sort name on MusicBrainz…</Small>
									if (!v && mbState === 'failed') return <Warn>MusicBrainz did not answer. <button className="underline" onClick={() => setMbTry(n => n + 1)}>Try again</button> or type one.</Warn>
									const use = <button className="underline" onClick={() => setFields(f => ({ ...f, ALBUMARTISTSORT: mbSort }))}>Use it</button>  // ADR 0118
									if (!v && mbSort) return <Warn>No sort name. MusicBrainz: {mbSort}. {use}</Warn>
									if (!v) return <Warn>No sort name. Choose a MusicBrainz release to fill it, or type one.</Warn>
									if (mbSort && v !== mbSort) return <Warn>MusicBrainz: {mbSort}. {use}</Warn>
									if (mbSort && !d.fields.ALBUMARTISTSORT) return <Small>Filled from MusicBrainz; saved with Save.</Small>
									return null
								})()}
							</Field>
							<div />
							<Field label="Album Format" help="For example CD, SACD, Vinyl. Filled from Discogs when a release is assigned; type over it to change it. Empty means CD.">
								<Input value={fields.ALBUM_FORMAT ?? ''} onChange={e => setFields({ ...fields, ALBUM_FORMAT: e.target.value })} />
							</Field>
							<Field label="Album Edition" help="For example Remastered or Gold Disc. Part of the version string."><Input value={fields.ALBUM_EDITION ?? ''} onChange={e => setFields({ ...fields, ALBUM_EDITION: e.target.value })} /></Field>
						</div>
						<div className="grid grid-cols-3 gap-x-6">
							<Field label="Catalog #" help="From Discogs, read-only."><Input readOnly tabIndex={-1} className="bg-slate-50 text-slate-600" value={d.catalog ?? ''} /></Field>
							<Field label="Year Release" help="From Discogs, read-only."><Input readOnly tabIndex={-1} className="bg-slate-50 text-slate-600" value={dval('ALBUM_RELEASE_YEAR')} /></Field>
							<Field label="Year Master Release" help="From Discogs, read-only."><Input readOnly tabIndex={-1} className="bg-slate-50 text-slate-600" value={dval('ALBUM_MASTER_YEAR')} /></Field>
						</div>
						<div className="grid grid-cols-2 gap-x-6">
							<Field label="Discogs Release ID">
								<div className="flex items-center gap-1 py-1">
									<IdBadge l="D" v={d.discogs_id || ''} full q={searchQuery(a)} />
									<button onClick={openDiscogs} title={d.discogs_id ? 'Change the Discogs release' : 'Choose the Discogs release'} className="rounded-full p-1 hover:bg-slate-100"><Pencil className="size-3.5" /></button>
								</div>
							</Field>
							<Field label="Musicbrainz Release ID">
								<div className="flex items-center gap-1 py-1">
									<IdBadge l="MB" v={mbid || ''} full q={searchQuery(a)} />
									<button onClick={openMb} title={mbid ? 'Change the MusicBrainz release' : 'Choose the MusicBrainz release'} className="rounded-full p-1 hover:bg-slate-100"><Pencil className="size-3.5" /></button>
								</div>
							</Field>
						</div>
					</div>
				)}
				{t === 'tracks' && <TrackTable rows={tracks} setRows={setTracks} openLyrics={file => openLyrics(a.path, file)} />}
				{(t === 'discogs' || t === 'musicbrainz') && (() => {
					const rows: { key: string; value: string }[] = t === 'discogs' ? d.discogs : d.musicbrainz
					return (
						<>
							<p className="mb-3 text-[13px] text-slate-600">{t === 'discogs' ? 'Written from the Discogs release, so edit the release choice rather than these values. The overrides on the Album tab take precedence over ALBUM and ALBUMARTIST.' : 'Written by the MusicBrainz release choice; the release ID itself is on the Album tab.'}</p>
							<table className="w-full text-sm">
								<tbody>
									{rows.length ? rows.map(r => (
										<tr key={r.key} className="border-b text-slate-700"><td className="w-72 py-1 align-top font-mono text-xs">{r.key}</td><td className="whitespace-pre-wrap break-words">{r.value}</td></tr>
									)) : <tr><td className="text-slate-500">{t === 'discogs' ? 'No Discogs tags yet. Run fixes to write them.' : 'No MusicBrainz tags yet. Choose a MusicBrainz release.'}</td></tr>}
								</tbody>
							</table>
						</>
					)
				})()}
				{t === 'other' && (
					<>
						<p className="mb-3 text-[13px] text-slate-600">Every other tag in the files, as the first file has it. Lyrics are edited per track. These are read-only.</p>
						<table className="w-full text-sm">
							<tbody>
								{d.other.length ? d.other.map((r: { key: string; value: string; files: number; of: number; varies: boolean }) => (
									<tr key={r.key} className="border-b text-slate-700">
										<td className="w-72 py-1 align-top font-mono text-xs">{r.key}</td>
										<td className="break-all" title={r.value}><span className="line-clamp-2">{r.value}</span></td>
										<td className="w-36 whitespace-nowrap pl-2 text-right align-top text-xs text-slate-500">{[r.files < r.of ? `${r.files} of ${r.of} files` : '', r.varies ? 'differs' : ''].filter(Boolean).join(' · ')}</td>
									</tr>
								)) : <tr><td className="text-slate-500">No other tags.</td></tr>}
							</tbody>
						</table>
					</>
				)}
			</div>
		</Shell>
	)
}

/** After a move: what is left in the album's folder of the staging folder, and Delete / Cancel (ADR 0072). */
export function CleanupDialog({ path, onClose, done }: { path: string | null; onClose: () => void; done: () => void }) {
	const [d, setD] = useState<any>(null), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
	useEffect(() => {
		if (!path) return
		setD(null); setErr(''); setBusy(false)
		api('/api/folder?path=' + encodeURIComponent(path)).then(setD, e => setErr(e.message))
	}, [path])
	const remove = async () => {
		setBusy(true)
		try {
			const r = await post('/api/folder/delete', { path })
			toast.success(`Folder deleted (${r.files} file${r.files === 1 ? '' : 's'}, ${fmtBytes(r.bytes)})`)
			onClose(); done()
		} catch (e: any) { setErr(e.message); setBusy(false) }
	}
	return (
		<Shell open={!!path} onClose={onClose} title="Delete the folder?" wide="sm:max-w-[40rem]" err={err} save={remove} saveLabel={busy ? 'Deleting…' : 'Delete'} saveDisabled={!d || busy || d.audio > 0} danger>
			{d && (
				<div className="space-y-3 text-sm">
					<p>The songs of this album are in the library. <span className="font-mono">{d.name}</span> in the staging folder still holds {d.count ? `${d.count} file${d.count === 1 ? '' : 's'} (${fmtBytes(d.bytes)})` : 'no files'}{d.dirs ? ` and ${d.dirs} subfolder${d.dirs === 1 ? '' : 's'}` : ''}. Delete deletes the folder, {d.dirs ? 'its subfolders ' : ''}and everything in {d.dirs ? 'them' : 'it'}.</p>
					{d.audio > 0 && <p className="rounded-md bg-rose-50 p-2 text-rose-800">{d.audio} song{d.audio === 1 ? ' is' : 's are'} still in this folder, so it cannot be deleted.</p>}
					{(d.count > 0 || d.dirs > 0) && (
						<div className="max-h-72 overflow-y-auto rounded-md border">
							<table className="w-full text-xs">
								<tbody>
									{(d.folders ?? []).map((f: string) => (
										<tr key={'d' + f} className="border-b"><td className="break-all px-2 py-1 font-mono">{f}/</td><td className="whitespace-nowrap px-2 py-1 text-right text-slate-500">subfolder</td></tr>
									))}
									{d.files.map((f: { path: string; size: number }) => (
										<tr key={f.path} className="border-b last:border-0"><td className="break-all px-2 py-1 font-mono">{f.path}</td><td className="whitespace-nowrap px-2 py-1 text-right tabular-nums text-slate-500">{fmtBytes(f.size)}</td></tr>
									))}
									{d.truncated && <tr><td className="px-2 py-1 text-slate-500" colSpan={2}>and {d.count - d.files.length} more files</td></tr>}
								</tbody>
							</table>
						</div>
					)}
				</div>
			)}
		</Shell>
	)
}
