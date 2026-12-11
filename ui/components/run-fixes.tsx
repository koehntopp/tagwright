'use client'

import { Shell } from '@/components/dialogs'
import { Album, title } from '@/lib/api'

export const isFixedAlbum = (album: Album | null | undefined) => album?.status === 'fixed'

export function RunFixesDialog({ album, running, onClose, onCancel, onConfirm }: {
	album: Album | null
	running: boolean
	onClose: () => void
	onCancel: () => void
	onConfirm: () => void
}) {
	if (!album) return null
	return (
		<Shell open onClose={onClose} onCancel={onCancel} title="Run fixes again?" wide="sm:max-w-[28rem]"
			save={onConfirm} saveLabel={running ? 'Running…' : 'Run fixes'} saveDisabled={running} danger={running}>
			<div className="space-y-2 text-sm">
				<p>
					<span className="font-medium">{title(album)}</span> already passes every required pipeline step
					({album.steps_done}/6 done).
				</p>
				<p className="text-slate-600">
					Run fixes again anyway? This recomputes dynamic range, ReplayGain, fingerprints, tags, lyrics and filenames —
					it may change nothing, rewrite tags, or fail.
				</p>
				<button type="button" className="sr-only" onClick={onCancel} aria-hidden="true" tabIndex={-1} />
			</div>
		</Shell>
	)
}
