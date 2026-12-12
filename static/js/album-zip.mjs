import { Zip, ZipPassThrough } from '../vendor/fflate/0.8.2/browser.mjs';

function uniqueEntryName(filename, names) {
    const extensionStart = filename.lastIndexOf('.');
    const stem = filename.slice(0, extensionStart);
    const extension = filename.slice(extensionStart);
    let candidate = filename;
    for (let copy = 2; names.has(candidate.toLowerCase()); copy++) {
        candidate = `${stem} (${copy})${extension}`;
    }
    names.add(candidate.toLowerCase());
    return candidate;
}

export async function buildAlbumZip(tracks, updateProgress) {
    if (tracks.length > 0xffff) {
        throw new Error('Too many files for a ZIP archive');
    }
    const chunks = [];
    const names = new Set();
    let outputSize = 0;
    const zip = new Zip((error, chunk) => {
        if (error) {
            throw error;
        }
        outputSize += chunk.byteLength;
        if (outputSize >= 0xffffffff) {
            throw new Error('Album exceeds ZIP size limit');
        }
        chunks.push(chunk);
    });

    for (const [index, track] of tracks.entries()) {
        const response = await fetch(track.file, { mode: 'same-origin', redirect: 'error' });
        const type = response.headers.get('Content-Type')?.split(';', 1)[0].toLowerCase();
        const isAudio = type?.startsWith('audio/') || type === 'application/octet-stream';
        if (response.status !== 200 || !response.body || !isAudio) {
            await response.body?.cancel();
            throw new Error('Could not fetch album track');
        }

        const entry = new ZipPassThrough(uniqueEntryName(track.filename, names));
        zip.add(entry);
        const reader = response.body.getReader();
        try {
            for (let chunk = await reader.read(); !chunk.done; chunk = await reader.read()) {
                entry.push(chunk.value);
            }
            entry.push(new Uint8Array(), true);
        } finally {
            await reader.cancel();
            reader.releaseLock();
        }
        updateProgress(index + 1);
    }
    zip.end();
    return new Blob(chunks, { type: 'application/zip' });
}
