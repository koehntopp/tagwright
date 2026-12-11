'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { GripVertical, Info, Plus, RotateCw, X } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Shell } from '@/components/dialogs'
import { Chip, LibraryStatus, Tpl, api, post } from '@/lib/api'

const ago = (t: number) => {
	if (!t) return 'never'
	const s = Math.max(0, Math.round(Date.now() / 1000 - t))
	return s < 90 ? `${s} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`
}
const n = (x: number) => x.toLocaleString('en-US')
const plural = (x: number, one: string, many = one + 's') => `${n(x)} ${x === 1 ? one : many}`

export function useLibrary() {
	const [st, setSt] = useState<LibraryStatus | null>(null)
	const load = useCallback(async () => { try { setSt(await api('/api/library')) } catch { /* the server restarts now and then */ } }, [])
	useEffect(() => {
		let live = true
		const tick = async () => { if (live) await load() }
		void tick()
		const id = setInterval(() => void tick(), 3000)
		return () => { live = false; clearInterval(id) }
	}, [load])
	return { st, reload: load }
}

function describe(st: LibraryStatus) {
	if (st.phase === 'error') return { dot: 'bg-rose-500', text: st.error || 'Error' }
	if (st.phase === 'scanning' || st.phase === 'planning') return { dot: 'animate-pulse bg-sky-500', text: st.message || 'Scanning…' }
	if (st.phase === 'moving') return { dot: 'animate-pulse bg-sky-500', text: st.message || 'Moving files…' }
	if (!st.apply && st.planned.length) return { dot: 'bg-amber-500', text: `Report only: ${st.planned.length} move${st.planned.length > 1 ? 's' : ''} planned` }
	if (st.phase === 'waiting') return { dot: 'bg-amber-500', text: st.message || 'Waiting for files to settle' }
	if (st.unplaced.length) return { dot: 'bg-amber-500', text: `${st.unplaced.length} file${st.unplaced.length > 1 ? 's' : ''} cannot be placed` }
	return { dot: 'bg-emerald-500', text: st.phase === 'starting' ? 'Starting…' : 'Up to date' }
}

export function LibraryIndicator({ st, open }: { st: LibraryStatus | null; open: () => void }) {
	if (!st) return <div className="flex-1 text-slate-400">Library…</div>
	const d = describe(st)
	return (
		<button onClick={open} title="Library status" className="flex min-w-0 flex-1 items-center gap-2 rounded-lg px-1 py-1 text-left hover:bg-white/60">
			<span className={`size-2 shrink-0 rounded-full ${d.dot}`} />
			<div className="min-w-0 flex-1 leading-tight">
				<div className="truncate font-medium">{plural(st.artists, 'artist')} · {plural(st.albums, 'album')} · {plural(st.tracks, 'track')}</div>
				<div className="truncate text-slate-500">{d.text}</div>
			</div>
		</button>
	)
}

const Section = ({ title, children }: { title: string; children: React.ReactNode }) => (
	<div className="mt-4 first:mt-0">
		<h4 className="mb-1 text-xs font-medium uppercase tracking-wider text-slate-500">{title}</h4>
		{children}
	</div>
)
const Row = ({ a, b }: { a: string; b?: string }) => (
	<li className="grid grid-cols-[1fr] gap-0 border-b border-slate-100 py-1 text-xs last:border-0">
		<span className="truncate font-mono" title={a}>{a}</span>
		{b && <span className="truncate text-slate-500" title={b}>{b}</span>}
	</li>
)

export function LibraryDialog({ open, onClose, st, reload }: { open: boolean; onClose: () => void; st: LibraryStatus | null; reload: () => void }) {
	const [busy, setBusy] = useState(false)
	if (!st) return null
	const d = describe(st)
	const rescan = async () => {
		setBusy(true)
		try { await post('/api/library/rescan', {}); toast.success('Re-analysis started'); reload() } catch (e: any) { toast.error(e.message) }
		setBusy(false)
	}
	return (
		<Shell open={open} onClose={onClose} title="Library" cancelLabel="Close" wide="sm:max-w-[40rem]" header={<span className={`size-2 rounded-full ${d.dot}`} />}>
			<div className="grid grid-cols-3 gap-2 text-center">
				{[['Album artists', st.artists], ['Albums', st.albums], ['Tracks', st.tracks]].map(([l, v]) => (
					<div key={l as string} className="rounded-xl bg-slate-100 py-2"><div className="text-xl font-semibold">{n(v as number)}</div><div className="text-xs text-slate-500">{l}</div></div>
				))}
			</div>
			<p className="mt-3 text-sm">{d.text}</p>
			<p className="mt-1 break-all font-mono text-[11px] text-slate-500">{st.root}</p>
			<p className="mt-1 text-xs text-slate-500">Last scan {ago(st.last_scan)}, last full pass {ago(st.last_full)}. {st.apply ? `Changes are applied after ${st.cooldown} s without any change.` : 'Report only: nothing is moved (turn on Apply in Settings, Library).'}</p>
			<div className="mt-3 max-h-[45vh] overflow-y-auto pr-1">
				{st.recent.length > 0 && <Section title="Recent activity"><ul>{st.recent.slice(0, 15).map((r, i) => <Row key={i} a={r.text} b={ago(r.t)} />)}</ul></Section>}
				{st.planned.length > 0 && <Section title={st.apply ? `Waiting to move (${st.waiting})` : `Planned moves (${st.planned.length})`}><ul>{st.planned.slice(0, 20).map(m => <Row key={m.from} a={m.from} b={'→ ' + m.to} />)}</ul></Section>}
				{st.unplaced.length > 0 && <Section title={`Cannot be placed (${st.unplaced.length})`}><ul>{st.unplaced.slice(0, 30).map(u => <Row key={u.path} a={u.path} b={u.reason} />)}</ul></Section>}
				{st.skipped.length > 0 && <Section title={`Skipped, conflicting names (${st.skipped.length})`}><ul>{st.skipped.slice(0, 30).map(u => <Row key={u.path} a={u.path} b={u.reason} />)}</ul></Section>}
			</div>
			<div className="mt-4 flex items-center gap-2">
				<Button size="sm" variant="outline" disabled={busy} onClick={rescan} title="Forget what is known about the folders and read everything again"><RotateCw className="size-3.5" />Re-analyze</Button>
				<span className="text-xs text-slate-500">Lists every folder and file again; a large library takes a while.</span>
			</div>
		</Shell>
	)
}

// ---- Settings: the Library tab ----

type Pal = { key: string; label: string }
type Drag = { src: string; idx: number; chip: Chip }
const FORMATS: Record<string, string> = { text: 'Text', num: 'Number, zero-padded', int: 'Number', year: 'Year (4 digits)' }
const clone = (t: Tpl): Tpl => JSON.parse(JSON.stringify(t))
const rowOf = (t: Tpl, key: string): Chip[] => (key === 'file' ? t.filename : key === 'disc' ? t.disc_folder! : t.folders[+key.slice(1)])

const STRING_TAGS: [string, string][] = [
	['%albumartist', 'Album artist'], ['%artist', 'Artist'], ['%albumartistsort', 'Sort album artist'],
	['%artistinitial', 'Artist initial'], ['%album', 'Album'], ['%albumversion', 'Album + version'],
	['%version', 'Version'], ['%edition', 'Edition'], ['%format', 'Format'], ['%catalog', 'Catalog #'],
	['%year', 'Year'], ['%originalyear', 'Original year'], ['%disc', 'Disc'], ['%track', 'Track'],
	['%title', 'Title'], ['%discsubtitle', 'Disc subtitle'],
]

export function LibraryTab({ lib, setLib }: { lib: any; setLib: (l: any) => void }) {
	const tpl: Tpl = lib.template, pal: Pal[] = lib.palette
	const label = (k?: string) => pal.find(p => p.key === k)?.label || k || ''
	const [drag, setDrag] = useState<Drag | null>(null), [over, setOver] = useState<string>(''), [sel, setSel] = useState<{ row: string; idx: number } | null>(null)
	const [picked, setPicked] = useState<Drag | null>(null)
	const [infoOpen, setInfoOpen] = useState(false)  // the "About tags and rows" popup (info button)
	const mode: string = lib.template_mode ?? 'chips'
	const ts: string = lib.template_string ?? ''
	const setTs = (v: string) => setLib({ ...lib, template_string: v })
	// Tap a template tag button once to insert it, twice (double-tap) to insert it as an
	// optional {...} block. The first tap waits briefly so a double-tap does not insert twice.
	const insertTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})
	useEffect(() => () => { Object.values(insertTimers.current).forEach(clearTimeout) }, [])
	const tapTag = (ph: string) => {
		const append = (s: string) => setLib((prev: any) => ({ ...prev, template_string: (prev.template_string ?? '') + s }))
		const pending = insertTimers.current[ph]
		if (pending) {
			clearTimeout(pending)
			delete insertTimers.current[ph]
			append(`{${ph}}`)
			return
		}
		insertTimers.current[ph] = setTimeout(() => { delete insertTimers.current[ph]; append(ph) }, 300)
	}
	const [prev, setPrev] = useState<any>(null)
	const setTpl = (t: Tpl) => setLib({ ...lib, template: t })
	const mutate = (fn: (t: Tpl) => void) => { const t = clone(tpl); fn(t); setTpl(t) }

	useEffect(() => {
		const id = setTimeout(() => { post('/api/library/preview', { template: tpl, template_string: mode === 'string' ? ts : '', template_mode: mode, separator: lib.separator ?? '_' }).then(setPrev, () => setPrev(null)) }, 400)
		return () => clearTimeout(id)
	}, [tpl, lib.separator, ts, mode])  // separator and naming mode change the preview too

	// No tag twice in the same box (ADR 0137): reuse in another row is fine.
	const canPlace = (d: Drag, row: string) => {
		if (!d.chip.tag) return true
		const inRow = rowOf(tpl, row).findIndex(c => c.tag === d.chip.tag)
		if (inRow >= 0 && !(d.src === row && d.idx === inRow)) {
			toast.error(`${label(d.chip.tag)} is already in this row`)
			return false
		}
		return true
	}
	const place = (d: Drag, row: string, at: number) => {
		if (!canPlace(d, row)) return
		mutate(t => {
			if (d.src !== 'palette') {
				const src = rowOf(t, d.src)
				src.splice(d.idx, 1)
				if (d.src === row && d.idx < at) at -= 1
			}
			rowOf(t, row).splice(at, 0, d.chip)
		})
		setSel(null)
	}
	const drop = (row: string, at: number) => {
		const d = drag
		setDrag(null); setOver('')
		if (d) place(d, row, at)
	}
	// Tap-to-place (ADR 0132): HTML5 drag does not fire from touch. Tap a palette
	// tag (or an existing chip) to pick it up, then tap a row box to place it
	// there — any tag into any row, in order. Tapping the picked chip again
	// puts it back; tapping a row with nothing picked selects its first chip.
	// Three-tap cycle on the palette (ADR 0136): tap a tag to select it, tap again to
	// select it as optional, tap a third time to put it back. No hint bar: the chip's
	// own highlight (softer, dotted outline when optional) shows the state.
	const tapPalette = (d: Drag) => {
		const same = picked?.src === 'palette' && (picked.chip.tag ? picked.chip.tag === d.chip.tag : !d.chip.tag)
		if (!same) { setPicked(d); return }
		if (!picked.chip.optional) { setPicked({ ...d, chip: { ...d.chip, optional: true } }); return }
		setPicked(null)
	}
	const pickedOpt = picked?.src === 'palette' && !!picked.chip.optional
	const tapRow = (row: string, at: number, chips: Chip[]) => {
		if (picked) {
			place(picked, row, at)
			setPicked(null)
			return
		}
		if (chips.length && !sel) setSel({ row, idx: 0 })
		else if (sel?.row === row) setSel(null)
	}
	const rows = [...tpl.folders.map((_, i) => ({ key: 'f' + i, name: `Folder level ${i + 1}` })), ...(tpl.disc_folder ? [{ key: 'disc', name: 'Disc folder (multi-disc albums only)' }] : []), { key: 'file', name: 'File name (the extension is added)' }]
	const chipText = (c: Chip) => {
		const base = c.tag ? label(c.tag) + (c.fmt && c.fmt !== 'text' ? ` · ${c.fmt === 'num' ? `#${c.pad || ''}` : c.fmt}` : '') + (c.fallback ? ` / ${label(c.fallback)}` : '') : `“${c.text}”`
		return base + (c.optional ? ' · optional' : '')
	}
	// The last tag of a multi-unit fallback chain (adjacent optionals with no text between
	// them, ADR 0141): it carries the solid outline as the chain's terminus; earlier members
	// of the chain stay dotted. Text between optionals breaks the chain, so units separated
	// by text are each a chain of one and stay dotted.
	const chainLast = (chips: Chip[]) => {
		const last = new Set<number>()
		let i = 0
		while (i < chips.length) {
			if (!chips[i].optional) { i++; continue }
			const units: { tag: number; trailing: boolean }[] = []
			let cur = -1, trailing = false
			while (i < chips.length && (chips[i].optional || !chips[i].tag)) {
				if (chips[i].tag) { if (cur >= 0) units.push({ tag: cur, trailing }); cur = i; trailing = false }
				else if (cur >= 0) trailing = true
				i++
			}
			if (cur >= 0) units.push({ tag: cur, trailing })
			let group: typeof units = []
			for (const u of units) {
				if (group.length && group[group.length - 1].trailing) { if (group.length > 1) last.add(group[group.length - 1].tag); group = [] }
				group.push(u)
			}
			if (group.length > 1) last.add(group[group.length - 1].tag)
		}
		return last
	}
	const selChip = sel ? rowOf(tpl, sel.row)?.[sel.idx] : undefined
	const patch = (p: Partial<Chip>) => sel && mutate(t => { Object.assign(rowOf(t, sel.row)[sel.idx], p) })
	const field = 'h-8 rounded-md border border-slate-300 bg-white px-2 text-sm'

	return (
		<div className="space-y-4">
			<div className="grid grid-cols-1 gap-2 sm:grid-cols-3 sm:gap-3">
				<div className="flex min-h-10 items-center gap-2 text-sm">Mode<span role="group" aria-label="Apply changes or dry run" className="ml-auto flex rounded-full border border-slate-300 bg-white p-0.5 sm:ml-0"><button type="button" aria-pressed={!lib.apply} onClick={() => setLib({ ...lib, apply: false })} className={`min-h-9 rounded-full px-3.5 py-1.5 text-xs font-medium sm:min-h-8 ${!lib.apply ? 'bg-emerald-600 text-white' : 'text-emerald-700 hover:bg-emerald-50'}`}>Dry-run</button><button type="button" aria-pressed={lib.apply} onClick={() => setLib({ ...lib, apply: true })} className={`min-h-9 rounded-full px-3.5 py-1.5 text-xs font-medium sm:min-h-8 ${lib.apply ? 'bg-rose-600 text-white' : 'text-rose-700 hover:bg-rose-50'}`}>Apply changes</button></span></div>
				<label className="flex min-h-10 items-center gap-2 whitespace-nowrap text-sm">Cooldown (s)<Input type="number" min={0} className="ml-auto h-9 w-24 sm:ml-0 sm:h-8 sm:w-20" value={lib.cooldown} onChange={e => setLib({ ...lib, cooldown: e.target.value })} /></label>
				<label className="flex min-h-10 items-center gap-2 whitespace-nowrap text-sm">Check every (s)<Input type="number" min={10} className="ml-auto h-9 w-24 sm:ml-0 sm:h-8 sm:w-20" value={lib.interval} onChange={e => setLib({ ...lib, interval: e.target.value })} /></label>
				<label className="flex min-h-10 items-center gap-2 whitespace-nowrap text-sm" title="Between side-by-side tag values, and inside a tag value in place of its spaces (default _; a space works too)">Separator<Input type="text" maxLength={3} className="ml-auto h-9 w-16 font-mono sm:ml-0 sm:h-8 sm:w-16" value={lib.separator ?? '_'} onChange={e => setLib({ ...lib, separator: e.target.value })} />{(lib.separator ?? '_') === ' ' && <span className="text-xs text-slate-500">(space)</span>}<span className="font-mono text-xs text-slate-500" title="How two values joined by this separator will look">A{(lib.separator ?? '_') === ' ' ? '␣' : (lib.separator ?? '_')}B</span></label>
			</div>
			<div className="flex min-h-10 items-center gap-2 text-sm">Naming<span role="group" aria-label="Naming style" className="ml-auto flex rounded-full border border-slate-300 bg-white p-0.5 sm:ml-0"><button type="button" aria-pressed={mode === 'chips'} onClick={() => setLib({ ...lib, template_mode: 'chips' })} className={`min-h-9 rounded-full px-3.5 py-1.5 text-xs font-medium sm:min-h-8 ${mode === 'chips' ? 'bg-sky-600 text-white' : 'text-sky-700 hover:bg-sky-50'}`}>Chips</button><button type="button" aria-pressed={mode === 'string'} onClick={() => setLib({ ...lib, template_mode: 'string' })} className={`min-h-9 rounded-full px-3.5 py-1.5 text-xs font-medium sm:min-h-8 ${mode === 'string' ? 'bg-violet-600 text-white' : 'text-violet-700 hover:bg-violet-50'}`}>Template string</button></span></div>

			{mode === 'string' ? (
			<div>
				<div className="mb-1 text-sm font-medium">Naming template <span className="font-normal text-slate-500">(saved alongside the chip layout; switch back anytime)</span></div>
				<textarea value={ts} onChange={e => setTs(e.target.value)} placeholder="%albumartist/%album{/%disc}/{%track - }%title" rows={3} autoCapitalize="off" autoCorrect="off" autoComplete="off" spellCheck={false} className="min-h-24 w-full rounded-lg border border-input bg-transparent px-3 py-2 font-mono text-base leading-relaxed outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 sm:min-h-20 sm:text-sm" />
				<div className="mt-1.5 flex flex-wrap gap-1.5">
					{STRING_TAGS.map(([ph, label]) => (
						<button key={ph} type="button" onClick={() => tapTag(ph)} title={`Insert ${ph} (${label}); double-tap to insert it as optional {${ph}}`} className="inline-flex min-h-9 touch-manipulation items-center rounded-full border border-slate-300 bg-white px-3 py-1.5 font-mono text-xs hover:bg-slate-50 sm:min-h-7 sm:py-0.5">{ph}</button>
					))}
				</div>
				<p className="mt-2 text-xs leading-relaxed text-slate-500">
					Tags are written <span className="font-mono">%likethis</span> (the name ends at the first non-letter). A block in {'{'}braces{'}'} prints only when every tag inside it has a value — for example {'{%track - }'} prints “01 - ” only when there is a track number, and {'{/%disc}'} makes a disc folder only when there is a disc. <span className="font-mono">/</span> separates folders from the file name; empty segments are skipped. %track is zero-padded to two digits. Double-tap a tag button to insert it as an optional block.
				</p>
				<div className="mt-2 flex flex-wrap gap-2">
					<Button size="sm" variant="outline" className="min-h-10 sm:min-h-7" onClick={() => setTs('%albumartist/%albumversion/{Disc %disc/}%disc_%track_%title')}>Bliss-style example</Button>
					<Button size="sm" variant="outline" className="min-h-10 sm:min-h-7" onClick={() => setTs('%albumartist/%album{/%disc}/{%track - }%title')}>Optional-parts example</Button>
					<Button size="sm" variant="ghost" className="min-h-10 sm:min-h-7" onClick={() => setTs('')}>Clear template</Button>
				</div>
			</div>
			) : (
			<>
			<div>
				<div className="mb-1 flex flex-wrap items-center gap-1.5 text-sm font-medium">Tags <span className="font-normal text-slate-500">(tap a tag once to select, again as optional, again to put back — then tap a row below, or drag)</span><button type="button" onClick={() => setInfoOpen(true)} aria-label="About tags and rows" title="About tags and rows" className="grid size-8 shrink-0 place-items-center rounded-full text-slate-400 hover:bg-slate-100 hover:text-slate-700"><Info className="size-4" /></button></div>
				{picked ? (
					<p className="mb-1.5 text-xs leading-relaxed text-sky-800">
						<span className="font-medium">{label(picked.chip.tag) || `“${picked.chip.text ?? ''}”`}</span>
						{picked.chip.optional ? ' selected as optional — tap a row to place it' : ' selected — tap a row to place it, tap it again for optional'}
					</p>
				) : sel && selChip ? (
					<p className="mb-1.5 text-xs leading-relaxed text-sky-800">
						<span className="font-medium">{chipText(selChip)}</span>
						{` selected in ${rows.find(r => r.key === sel.row)?.name ?? sel.row} · tap the chip to toggle optional`}
					</p>
				) : null}
				<div className="flex flex-wrap gap-1.5">
					{pal.map(p => {
						const chip: Chip = { tag: p.key, fmt: p.key === 'DISCNUMBER' || p.key === 'TRACKNUMBER' ? 'num' : p.key === 'DATE' || p.key === 'ORIGINALDATE' ? 'year' : 'text', pad: p.key === 'DISCNUMBER' || p.key === 'TRACKNUMBER' ? 2 : 0 }
						const isPicked = picked?.src === 'palette' && picked.chip.tag === p.key
						return (
							<button key={p.key} type="button" draggable title="Tap once to select, again to select as optional, again to put back" onDragStart={() => setDrag({ src: 'palette', idx: 0, chip })} onClick={() => tapPalette({ src: 'palette', idx: 0, chip })} aria-pressed={isPicked}
								className={`inline-flex min-h-9 cursor-grab items-center gap-1 rounded-full border px-3 py-1.5 text-xs sm:min-h-7 sm:py-0.5 ${isPicked && pickedOpt ? 'border-dotted border-sky-500 bg-sky-50 font-medium text-sky-900 opacity-80 ring-2 ring-sky-200' : isPicked ? 'border-sky-500 bg-sky-100 font-medium text-sky-900 ring-2 ring-sky-300' : 'border-slate-300 bg-white hover:bg-slate-50'}`}>
								<GripVertical className="size-3 text-slate-400" />{p.label}
							</button>
						)
					})}
					<button type="button" draggable title="Tap once to select, again to select as optional, again to put back" onDragStart={() => setDrag({ src: 'palette', idx: 0, chip: { text: '_' } })} onClick={() => tapPalette({ src: 'palette', idx: 0, chip: { text: '_' } })} aria-pressed={picked?.src === 'palette' && !picked.chip.tag}
						className={`inline-flex min-h-9 cursor-grab items-center gap-1 rounded-full border px-3 py-1.5 text-xs sm:min-h-7 sm:py-0.5 ${picked?.src === 'palette' && !picked.chip.tag && pickedOpt ? 'border-dotted border-sky-500 bg-sky-50 font-medium text-sky-900 opacity-80 ring-2 ring-sky-200' : picked?.src === 'palette' && !picked.chip.tag ? 'border-sky-500 bg-sky-100 font-medium text-sky-900 ring-2 ring-sky-300' : 'border-dashed border-slate-400 bg-white hover:bg-slate-50'}`}>
						<GripVertical className="size-3 text-slate-400" />Text
					</button>
				</div>
			</div>

			<div className="space-y-2">
				{rows.map(r => {
					const chips = rowOf(tpl, r.key)
					const lasts = chainLast(chips)
					return (
						<div key={r.key} className="flex flex-wrap items-center gap-2 max-sm:gap-y-1">
							<div className="flex items-center gap-1 text-xs font-medium text-slate-600 max-sm:basis-full max-sm:text-sm sm:w-44 sm:shrink-0">{r.name}
							{r.key.startsWith('f') && tpl.folders.length > 1 && <button title="Remove this level" onClick={() => { mutate(t => { t.folders.splice(+r.key.slice(1), 1) }); setSel(null) }} className="ml-auto grid size-8 place-items-center rounded-full text-slate-400 hover:text-rose-600 sm:hidden"><X className="size-4" /></button>}
							{r.key === 'disc' && <button title="No disc folder" onClick={() => { mutate(t => { t.disc_folder = null }); setSel(null) }} className="ml-auto grid size-8 place-items-center rounded-full text-slate-400 hover:text-rose-600 sm:hidden"><X className="size-4" /></button>}
							</div>
							<div role="button" tabIndex={0} aria-label={`${r.name}: tap to place the picked tag here, or tap to select its first chip`}
								onClick={() => tapRow(r.key, chips.length, chips)}
								onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); tapRow(r.key, chips.length, chips) } }}
								onDragOver={e => { e.preventDefault(); setOver(r.key) }} onDragLeave={() => setOver('')} onDrop={e => { e.preventDefault(); drop(r.key, chips.length) }}
								className={`flex min-h-11 flex-1 flex-wrap items-center gap-1 rounded-lg border px-1.5 py-1.5 outline-none focus-visible:ring-2 focus-visible:ring-sky-400 sm:min-h-9 ${picked ? 'border-sky-400 bg-sky-50/60' : ''} ${over === r.key ? 'border-sky-400 bg-sky-50' : 'border-slate-300 bg-slate-50'}`}>
								{chips.length === 0 && <span className="px-1 text-xs text-slate-400">{picked ? 'tap to place here' : 'drop tags here'}</span>}
								{chips.map((c, i) => {
									const isPicked = picked?.src === r.key && picked.idx === i
									const isSel = sel?.row === r.key && sel.idx === i
									return (
									<span key={c.tag ?? `text:${c.text}:${i}`} draggable title={(c.tag ? `Tag: ${label(c.tag)} — tap to toggle between default and optional` : `Literal text: “${c.text ?? ''}” — tap to toggle between default and optional`) + (c.optional ? ' Optional group: prints only when its tag has a value.' : '')}
										onDragStart={() => setDrag({ src: r.key, idx: i, chip: c })}
										onDragOver={e => { e.preventDefault(); e.stopPropagation(); setOver(r.key) }} onDrop={e => { e.preventDefault(); e.stopPropagation(); drop(r.key, i) }}
										onClick={e => { e.stopPropagation(); if (picked && !isPicked) { place(picked, r.key, i); setPicked(null); return } if (isPicked) { setPicked(null); return } mutate(t => { rowOf(t, r.key)[i].optional = !c.optional }); setSel({ row: r.key, idx: i }) }}
										className={`inline-flex min-h-9 cursor-grab items-center gap-1 rounded-full px-2.5 py-1 text-xs sm:min-h-7 sm:py-0.5 ${c.tag ? 'bg-slate-800 text-white' : 'border border-dashed border-slate-400 bg-white'} ${c.optional ? (lasts.has(i) ? 'opacity-80 outline-2 outline-solid outline-sky-600' : 'opacity-80 outline-2 outline-dotted outline-sky-500') : ''} ${isPicked ? 'ring-2 ring-inset ring-sky-400' : ''} ${isSel ? 'ring-2 ring-inset ring-sky-400' : ''}`}>
										{chipText(c)}
										<button title="Remove" onClick={e => { e.stopPropagation(); mutate(t => { rowOf(t, r.key).splice(i, 1) }); setSel(null); setPicked(null) }} className="grid size-6 place-items-center rounded-full opacity-60 hover:opacity-100 sm:size-auto sm:place-items-stretch"><X className="size-3.5 sm:size-3" /></button>
									</span>
									)
								})}
							</div>
							{r.key.startsWith('f') && tpl.folders.length > 1 && <button title="Remove this level" onClick={() => { mutate(t => { t.folders.splice(+r.key.slice(1), 1) }); setSel(null) }} className="grid size-8 shrink-0 place-items-center rounded-full text-slate-400 hover:text-rose-600 max-sm:hidden"><X className="size-4" /></button>}
							{r.key === 'disc' && <button title="No disc folder" onClick={() => { mutate(t => { t.disc_folder = null }); setSel(null) }} className="grid size-8 shrink-0 place-items-center rounded-full text-slate-400 hover:text-rose-600 max-sm:hidden"><X className="size-4" /></button>}
						</div>
					)
				})}
				<div className="flex flex-wrap gap-2 sm:pl-[11.5rem]">
					{tpl.folders.length < 4 && <Button size="sm" variant="outline" className="min-h-10 sm:min-h-7" onClick={() => mutate(t => { t.folders.push([]) })}><Plus className="size-3" />Folder level</Button>}
					{!tpl.disc_folder && <Button size="sm" variant="outline" className="min-h-10 sm:min-h-7" onClick={() => mutate(t => { t.disc_folder = [{ text: 'Disc ' }, { tag: 'DISCNUMBER', fmt: 'int' }] })}><Plus className="size-3" />Disc folder</Button>}
					<Button size="sm" variant="ghost" className="min-h-10 sm:min-h-7" onClick={() => { setTpl(clone(lib.default_template)); setSel(null); setPicked(null) }}>Reset to bliss default</Button>
				</div>
			</div>

			{selChip && (
				<div className="flex flex-wrap items-center gap-3 rounded-lg bg-slate-100 p-2 text-sm">
					{selChip.tag ? (<>
						<span className="font-medium">{label(selChip.tag)}</span>
						<label className="flex items-center gap-1">Format<select className={field} value={selChip.fmt || 'text'} onChange={e => patch({ fmt: e.target.value })}>{Object.entries(FORMATS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
						{selChip.fmt === 'num' && <label className="flex items-center gap-1">Digits<Input type="number" min={0} max={6} className="h-8 w-16" value={selChip.pad || 0} onChange={e => patch({ pad: +e.target.value })} /></label>}
						<label className="flex items-center gap-1" title="Used when this tag is empty. Off by default: an empty tag keeps the file where it is.">If empty use<select className={field} value={selChip.fallback || ''} onChange={e => patch({ fallback: e.target.value })}><option value="">nothing (file stays)</option>{pal.filter(p => p.key !== selChip.tag).map(p => <option key={p.key} value={p.key}>{p.label}</option>)}</select></label>
						<label className="flex min-h-9 items-center gap-1.5 sm:min-h-8" title="Consecutive optional tags act as a fallback chain: the first with a value prints, never both. An empty folder level becomes Unknown."><input type="checkbox" className="size-4 shrink-0" checked={!!selChip.optional} onChange={e => patch({ optional: e.target.checked })} />Optional group</label>
					</>) : (<>
						<label className="flex flex-wrap items-center gap-2">Literal text<Input className="h-8 w-40 font-mono" value={selChip.text} onChange={e => patch({ text: e.target.value })} /><span className="text-xs text-slate-500">printed exactly as typed</span></label>
						<label className="flex min-h-9 items-center gap-1.5 sm:min-h-8" title="With the optional tag next to it: this text prints only when that tag has a value."><input type="checkbox" className="size-4 shrink-0" checked={!!selChip.optional} onChange={e => patch({ optional: e.target.checked })} />Optional group</label>
					</>)}
				</div>
			)}

			</>
			)}

			{prev && (
				<div className="rounded-lg border border-slate-200 p-2 text-xs">
					<div className="mb-1 font-medium">Preview{prev.album && prev.album !== '.' ? <span className="font-normal text-slate-500"> · from {prev.album}</span> : null}</div>
					{prev.errors?.map((e: string) => <p key={e} className="text-rose-600">{e}</p>)}
					{prev.warnings?.map((e: string) => <p key={e} className="text-amber-600">{e}</p>)}
					{prev.album_dir && (
						<div className="mt-1 grid grid-cols-[5.5rem_1fr] gap-x-2 gap-y-0.5">
							<span className="text-slate-500">Album folder</span>
							<span className="break-all font-mono">{prev.album_dir}/</span>
							<span className="text-slate-500">File names</span>
							<ul className="max-h-40 space-y-0.5 overflow-y-auto font-mono">
								{prev.files?.filter((f: any) => f.name).slice(0, 12).map((f: any) => <li key={f.from} className="truncate" title={f.to}>{f.name}</li>)}
							</ul>
						</div>
					)}
					{prev.files?.some((f: any) => f.problem) && (
						<ul className="mt-1 space-y-0.5 font-mono text-amber-600">
							{prev.files.filter((f: any) => f.problem).slice(0, 4).map((f: any) => <li key={f.from} className="truncate" title={f.from}>{f.from.split('/').pop()}: {f.problem}</li>)}
						</ul>
					)}
					{!prev.files?.length && !prev.errors?.length && <p className="text-slate-400">No albums in the library yet.</p>}
				</div>
			)}

			<Dialog open={infoOpen} onOpenChange={setInfoOpen}>
				<DialogContent className="sm:max-w-[32rem]">
					<DialogHeader>
						<DialogTitle>Tags and rows</DialogTitle>
						<DialogDescription>How the layout editor’s chips work.</DialogDescription>
					</DialogHeader>
					<div className="space-y-3 text-sm leading-relaxed text-slate-700">
						{(picked || (sel && selChip)) && (
							<div className="rounded-lg bg-sky-50 p-3 text-sky-950">
								<p className="mb-1 text-xs font-medium uppercase tracking-wider text-sky-700">Current selection</p>
								{picked ? (
									<p><span className="font-medium">{label(picked.chip.tag) || `“${picked.chip.text ?? ''}”`}</span>
										{picked.chip.optional
											? ' is picked up as optional (softer, dotted outline) — tap a row box to place it there, or tap it again to put it back.'
											: ' is picked up — tap a row box to place it there, tap it again to pick it up as optional, or a third time to put it back.'}
									</p>
								) : sel && selChip ? (
									<p><span className="font-medium">{chipText(selChip)}</span>
										{` in ${rows.find(r => r.key === sel.row)?.name ?? sel.row} — ${selChip.optional ? 'optional: it prints only with its group, as a fallback chain (first value wins).' : 'default: it always prints; in a folder level an empty value becomes “Unknown”.'} Tap the chip to toggle it between default and optional; its controls are in the panel below the rows.`}
									</p>
								) : null}
							</div>
						)}
						<p>Dark chips are <strong>tags</strong> filled from each file. Dashed chips are <strong>literal text</strong> printed exactly as typed — for example “Disc ” before the disc number in the disc folder, which only multi-disc albums get.</p>
						<p>Mark consecutive chips <strong>Optional</strong> to make a group that only prints when its tag has a value: related tags side by side (Album artist, Artist) fall back to the first that has a value, never both. Text right after an optional tag belongs to that optional, and optional tags separated by text each print on their own. An empty folder level becomes “Unknown”, and a solid tag before an optional one is skipped when empty and the optional has a value.</p>
						<p>The separator joins side-by-side values and replaces the spaces inside a tag value.</p>
						<p>Tap a placed chip to toggle it between default and optional; tap × to remove it. The same tag cannot appear twice in one row, but may be reused in another row.</p>
					</div>
				</DialogContent>
			</Dialog>
		</div>
	)
}
