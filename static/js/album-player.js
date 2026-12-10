let currentTrack = 0;
let sound = null;
let progressInterval = null;
let albumTracks = [];
let isPlaying = false;
let isPaused = false;
let activePlayback = null;
let preferredPlayback = 'local';
let castCompletionHandled = false;

const artistNameElement = document.getElementById('artist-name');
const albumNameElement = document.getElementById('album-name');
const albumArtElement = document.getElementById('album-art');
const trackListElement = document.getElementById('track-list');
const trackInfoElement = document.getElementById('track-info');
const progressElement = document.getElementById('progress');
const volumeSlider = document.getElementById('volume');
const playPauseButton = document.getElementById('play-pause-button');
const downloadAlbumButton = document.getElementById('download-album-zip');
const albumZipStatus = document.getElementById('album-zip-status');
const seekReadout = document.getElementById('seek-readout');
const playerContainer = seekReadout.closest('.player-container');
const seekPreview = document.getElementById('seek-preview');
const progressContainer = document.getElementById('progress-container');
const volumeReadout = volumeSlider.closest('.volume-control');
const albumPath = new URLSearchParams(window.location.search).get('path');
let hoveredReadout = null;
let seekPointerX = null;
let volumeFocused = false;
let zipMessage = '';
let zipPreparing = false;

const musicBaseFolder = `${window.location.origin}/media/music/complete`;
const defaultAlbumArt = '/static/album-art/default_album_art.jpg';

function updatePlayPauseText(label) {
    const playPauseText = document.getElementById('play-pause-text');
    if (playPauseText) {
        playPauseText.textContent = label;
    }
    playPauseButton.dataset.tooltip = label;
}

function clearProgressTimer() {
    if (progressInterval) {
        clearInterval(progressInterval);
        progressInterval = null;
    }
}

function startProgressTimer() {
    clearProgressTimer();
    progressInterval = setInterval(updateProgress, 250);
}

function getCastContext() {
    if (typeof cast === 'undefined' || !cast.framework) {
        return null;
    }
    return cast.framework.CastContext.getInstance();
}

function getCastSession() {
    const context = getCastContext();
    return context ? context.getCurrentSession() : null;
}

function getCastMediaSession() {
    const session = getCastSession();
    return session ? session.getMediaSession() : null;
}

function updateCurrentTrackInfo(name) {
    if (trackInfoElement) {
        trackInfoElement.innerText = `Now Playing: ${name}`;
    }
}

function getCurrentTrackDuration() {
    const current = albumTracks[currentTrack];
    return current && current.duration ? current.duration : 0;
}

function getAlbumMetadata(trackName) {
    const metadata = new chrome.cast.media.MusicTrackMediaMetadata();
    metadata.title = trackName;
    metadata.albumName = albumNameElement ? albumNameElement.textContent : '';
    metadata.artist = artistNameElement ? artistNameElement.textContent : '';

    if (albumArtElement && albumArtElement.src) {
        metadata.images = [{ url: albumArtElement.src }];
    }

    return metadata;
}

function buildCastQueueItems() {
    return albumTracks.map(track => {
        const mediaInfo = new chrome.cast.media.MediaInfo(track.file, 'audio/mp3');
        mediaInfo.metadata = getAlbumMetadata(track.name);

        const queueItem = new chrome.cast.media.QueueItem(mediaInfo);
        queueItem.autoplay = true;
        queueItem.preloadTime = 10;
        return queueItem;
    });
}

function buildCastQueueData(startIndex) {
    const queueData = new chrome.cast.media.QueueData();
    queueData.items = buildCastQueueItems();
    queueData.startIndex = startIndex;
    queueData.repeatMode = chrome.cast.media.RepeatMode.OFF;
    return queueData;
}

function getCastQueueItem(media) {
    if (!media || !Array.isArray(media.items) || media.currentItemId == null) {
        return null;
    }

    return media.items.find(item => item.itemId === media.currentItemId) || null;
}

function getCastTrackDetails(media) {
    if (!media) {
        return { title: null, duration: 0 };
    }

    const queueItem = getCastQueueItem(media);
    const queueMedia = queueItem && queueItem.media ? queueItem.media : null;
    const baseMedia = media.media || null;
    const metadata = queueMedia && queueMedia.metadata ? queueMedia.metadata : baseMedia && baseMedia.metadata;
    const title = metadata && metadata.title ? metadata.title : null;
    const duration = (queueMedia && queueMedia.duration) || (baseMedia && baseMedia.duration) || 0;

    return { title, duration };
}

function syncCastMediaState(media) {
    if (!media) {
        return;
    }

    const castTrack = getCastTrackDetails(media);
    if (castTrack.title) {
        updateCurrentTrackInfo(castTrack.title);
        const playingIndex = albumTracks.findIndex(track => track.name === castTrack.title);
        if (playingIndex >= 0) {
            currentTrack = playingIndex;
        }
    }

    if (media.playerState === chrome.cast.media.PlayerState.PLAYING) {
        castCompletionHandled = false;
        setPlaybackState('cast', true);
    } else if (media.playerState === chrome.cast.media.PlayerState.PAUSED) {
        setPlaybackState('cast', false);
    } else if (
        media.playerState === chrome.cast.media.PlayerState.IDLE &&
        media.idleReason === chrome.cast.media.IdleReason.FINISHED &&
        !castCompletionHandled
    ) {
        castCompletionHandled = true;
        nextTrack(albumTracks, true);
    }
}

function attachCastMediaListener(media, fallbackTrackName) {
    if (!media) {
        return;
    }

    if (fallbackTrackName) {
        updateCurrentTrackInfo(fallbackTrackName);
    }

    syncCastMediaState(media);
    media.addUpdateListener(() => syncCastMediaState(media));
}

function stopLocalPlayback() {
    if (sound) {
        sound.stop();
        sound.unload();
        sound = null;
        updateControlReadouts();
    }
}

function setPlaybackState(source, playing) {
    activePlayback = source;
    if (source) {
        preferredPlayback = source;
    }
    isPlaying = playing;
    isPaused = !playing && source !== null;
    updatePlayPauseText(playing ? 'Pause' : 'Play');

    if (playing) {
        startProgressTimer();
    } else if (source !== 'cast') {
        clearProgressTimer();
    }
    updateProgress();
}

function fetchAlbumData(folderPath) {
    fetch(`/music/album/?path=${encodeURIComponent(folderPath)}`)
        .then(response => response.json())
        .then(data => {
            albumTracks = data.musicFiles.map(file => {
                const encodedFolderPath = encodeURIComponent(folderPath).replace(/%2F/g, '/');
                return {
                    file: `${musicBaseFolder}/${encodedFolderPath}/${encodeURIComponent(file)}`,
                    filename: file,
                    name: file.replace('.mp3', ''),
                    duration: data.trackDurations && data.trackDurations[file] ? Number(data.trackDurations[file]) : 0
                };
            });

            artistNameElement.textContent = data.albumInfo.artist;
            albumNameElement.textContent = data.albumInfo.album;
            albumArtElement.src = data.albumArt || defaultAlbumArt;

            renderTrackList();
            downloadAlbumButton.disabled = !albumTracks.length;
            trackInfoElement.innerText = 'Now Playing:';
        })
        .catch(error => console.error('Error fetching album data:', error));
}

function playTrack(index, tracks, castOnly = false) {
    if (!tracks.length) {
        return;
    }

    currentTrack = index;

    if (castOnly) {
        castAudio(currentTrack);
        return;
    }

    stopLocalPlayback();

    sound = new Howl({
        src: [tracks[currentTrack].file],
        preload: true,
        autoplay: true,
        html5: true,
        volume: volumeSlider ? Number(volumeSlider.value) : 1,
        onplay: function() {
            setPlaybackState('local', true);
        },
        onload: updateProgress,
        onpause: function() {
            setPlaybackState('local', false);
        },
        onstop: function() {
            clearProgressTimer();
        },
        onend: function() {
            nextTrack(tracks, false);
        }
    });

    sound.play();
    updateCurrentTrackInfo(tracks[currentTrack].name);
}

function nextTrack(tracks, castOnly = activePlayback === 'cast') {
    if (!tracks.length) {
        return;
    }
    if (castOnly) {
        const media = getCastMediaSession();
        if (media && typeof media.queueNext === 'function') {
            media.queueNext(
                null,
                () => {
                    castCompletionHandled = false;
                    syncCastMediaState(getCastMediaSession());
                },
                err => console.error('Failed to skip to next cast track', err)
            );
            return;
        }
    }
    currentTrack = (currentTrack + 1) % tracks.length;
    playTrack(currentTrack, tracks, castOnly);
}

function previousTrack(tracks, castOnly = activePlayback === 'cast') {
    if (!tracks.length) {
        return;
    }
    if (castOnly) {
        const media = getCastMediaSession();
        if (media && typeof media.queuePrev === 'function') {
            media.queuePrev(
                null,
                () => {
                    castCompletionHandled = false;
                    syncCastMediaState(getCastMediaSession());
                },
                err => console.error('Failed to skip to previous cast track', err)
            );
            return;
        }
    }
    currentTrack = (currentTrack - 1 + tracks.length) % tracks.length;
    playTrack(currentTrack, tracks, castOnly);
}

function pauseTrack() {
    if (activePlayback === 'cast') {
        const media = getCastMediaSession();
        if (!media) {
            return;
        }
        media.pause(
            null,
            () => setPlaybackState('cast', false),
            err => console.error('Failed to pause cast playback', err)
        );
        return;
    }

    if (!sound) {
        return;
    }

    sound.pause();
}

function resumeTrack() {
    if (activePlayback === 'cast') {
        const media = getCastMediaSession();
        if (!media) {
            if (albumTracks.length) {
                castAudio(currentTrack);
            }
            return;
        }
        media.play(
            null,
            () => setPlaybackState('cast', true),
            err => console.error('Failed to resume cast playback', err)
        );
        return;
    }

    if (sound) {
        sound.play();
    }
}

function togglePlayPause() {
    if (!albumTracks.length) {
        return;
    }

    if (!isPlaying && !isPaused) {
        if (preferredPlayback === 'cast' && getCastSession()) {
            castAudio(currentTrack);
        } else {
            playTrack(currentTrack, albumTracks);
        }
        return;
    }

    if (isPlaying) {
        pauseTrack();
    } else {
        resumeTrack();
    }
}

function setVolume(value) {
    if (sound) {
        sound.volume(Number(value));
    }
}

function castTrackDuration(media) {
    return getCurrentTrackDuration() || getCastTrackDetails(media).duration;
}

function playbackTiming() {
    let position;
    let duration;
    if (activePlayback === 'cast') {
        const media = getCastMediaSession();
        position = media?.getEstimatedTime();
        duration = castTrackDuration(media);
    } else if (sound) {
        position = sound.seek();
        duration = sound.duration();
    }
    if (Number.isFinite(position) && Number.isFinite(duration) && duration > 0) {
        return { position: Math.max(0, Math.min(position, duration)), duration };
    }
    return null;
}

function formatTrackTime(seconds) {
    const whole = Math.floor(seconds);
    const hours = Math.floor(whole / 3600);
    const minutes = Math.floor(whole / 60) % 60;
    const remainder = String(whole % 60).padStart(2, '0');
    return hours ? `${hours}:${String(minutes).padStart(2, '0')}:${remainder}` : `${minutes}:${remainder}`;
}

function seekTarget(clientX, duration) {
    const { left, width } = progressContainer.getBoundingClientRect();
    if (!Number.isFinite(duration) || duration <= 0 || width <= 0) {
        return null;
    }
    const offset = Math.max(0, Math.min(clientX - left, width));
    return { time: offset / width * duration, offset, width };
}

function updateSeekPreview(timing) {
    const target = playerContainer.dataset.tooltips !== 'off' && timing && seekPointerX !== null
        ? seekTarget(seekPointerX, timing.duration) : null;
    seekPreview.hidden = !target;
    if (target) {
        const label = formatTrackTime(target.time);
        if (seekPreview.textContent !== label) {
            seekPreview.textContent = label;
        }
        const halfWidth = seekPreview.offsetWidth / 2;
        const offset = Math.max(halfWidth, Math.min(target.offset, target.width - halfWidth));
        seekPreview.style.left = `${offset}px`;
    }
}

function updateControlReadouts(timing) {
    let seekHint = '';
    let current = null;
    if (hoveredReadout === seekReadout) {
        current = timing === undefined ? playbackTiming() : timing;
        if (current) {
            seekHint = `${formatTrackTime(current.position)} / ${formatTrackTime(current.duration)}`;
        }
    }
    updateSeekPreview(current);
    const volumeHint = hoveredReadout === volumeReadout || volumeFocused
        ? `${Math.round(Number(volumeSlider.value) * 100)}%` : '';

    for (const [element, message] of [[seekReadout, seekHint], [volumeReadout, volumeHint]]) {
        if (message && element.dataset.tooltip !== message) {
            element.dataset.tooltip = message;
        } else if (!message) {
            delete element.dataset.tooltip;
        }
    }
    const hint = seekHint || volumeHint;
    const status = zipPreparing ? zipMessage : hint || zipMessage;
    if (albumZipStatus.textContent !== status) {
        albumZipStatus.textContent = status;
    }
}

function updateProgress() {
    const timing = playbackTiming();
    if (timing) {
        progressElement.style.width = `${timing.position / timing.duration * 100}%`;
    } else if (activePlayback === 'cast') {
        progressElement.style.width = '0%';
    }
    updateControlReadouts(timing);
}

function renderTrackList() {
    trackListElement.innerHTML = '';
    albumTracks.forEach((track, index) => {
        const listItem = document.createElement('li');

        const trackNameContainer = document.createElement('div');
        trackNameContainer.className = 'track-name';

        const trackName = document.createElement('span');
        trackName.textContent = track.name;
        trackNameContainer.appendChild(trackName);

        const buttonContainer = document.createElement('div');
        buttonContainer.className = 'track-actions';

        const playButton = document.createElement('button');
        playButton.dataset.tooltip = 'Play track';
        playButton.setAttribute('aria-label', 'Play track');
        playButton.innerHTML = '<img src="/static/icons/play_arrow_37dp_007BFF_FILL0_wght400_GRAD0_opsz40.svg" alt="" width="24" height="24">';
        playButton.onclick = () => {
            const shouldCast = preferredPlayback === 'cast' && !!getCastSession();
            playTrack(index, albumTracks, shouldCast);
        };

        const downloadButton = document.createElement('button');
        downloadButton.dataset.tooltip = 'Download track';
        downloadButton.setAttribute('aria-label', 'Download track');
        downloadButton.innerHTML = '<img src="/static/icons/download_37dp_007BFF_FILL0_wght400_GRAD0_opsz40.svg" alt="" width="24" height="24">';
        downloadButton.onclick = () => downloadTrack(track);

        buttonContainer.appendChild(playButton);
        buttonContainer.appendChild(downloadButton);

        listItem.appendChild(trackNameContainer);
        listItem.appendChild(buttonContainer);

        trackListElement.appendChild(listItem);
    });
}

function downloadTrack(track) {
    const link = document.createElement('a');
    link.href = track.file;
    link.download = `${track.name}.mp3`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
}

function safeZipFilename(name) {
    const filename = name.replace(/[<>:"/\\|?*\u0000-\u001f\u007f]/gu, '_').replace(/[. ]+$/u, '');
    return /^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)/i.test(filename) ? `_${filename}` : filename;
}

function albumZipFilename() {
    const artist = safeZipFilename(artistNameElement.textContent.trim());
    const album = safeZipFilename(albumNameElement.textContent.trim());
    const folder = albumPath?.split(/[\\/]/u).filter(Boolean).at(-1) || '';
    const name = artist && album ? `${artist} - ${album}` : safeZipFilename(folder.trim()) || 'Album';
    return `${name}.zip`;
}

function downloadZipBlob(archive, filename) {
    const url = URL.createObjectURL(archive);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    try {
        link.click();
    } finally {
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
    }
}

async function downloadAlbumZip() {
    if (downloadAlbumButton.disabled || !albumTracks.length) {
        return;
    }

    const filename = albumZipFilename();
    const tracks = albumTracks.map(track => ({
        file: track.file,
        filename: safeZipFilename(track.filename),
    }));
    downloadAlbumButton.disabled = true;
    zipPreparing = true;
    zipMessage = '';
    updateControlReadouts();
    try {
        let destination;
        if (typeof window.showSaveFilePicker === 'function') {
            try {
                destination = await window.showSaveFilePicker({
                    suggestedName: filename,
                    types: [{ description: 'ZIP archive', accept: { 'application/zip': ['.zip'] } }],
                });
            } catch (error) {
                if (error.name === 'AbortError') {
                    return;
                }
                throw error;
            }
        }
        zipMessage = 'Preparing album ZIP…';
        updateControlReadouts();
        const { buildAlbumZip } = await import('./album-zip.mjs');
        const archive = await buildAlbumZip(tracks, completed => {
            zipMessage = `Preparing album ZIP: ${completed} of ${tracks.length} tracks.`;
            updateControlReadouts();
        });
        if (destination) {
            await archive.stream().pipeTo(await destination.createWritable());
        } else {
            downloadZipBlob(archive, filename);
        }
        zipMessage = '';
    } catch {
        zipMessage = 'Could not save the album ZIP. Please try again.';
    } finally {
        zipPreparing = false;
        updateControlReadouts();
        downloadAlbumButton.disabled = !albumTracks.length;
    }
}

window.__onGCastApiAvailable = function(isAvailable) {
    if (isAvailable) {
        initializeCastContext();
    }
};

function initializeCastContext(retries = 10) {
    const context = getCastContext();
    if (!context) {
        if (retries > 0) {
            window.setTimeout(() => initializeCastContext(retries - 1), 250);
            return;
        }
        console.error('Cast API not initialized');
        return;
    }

    context.setOptions({
        receiverApplicationId: chrome.cast.media.DEFAULT_MEDIA_RECEIVER_APP_ID,
        autoJoinPolicy: chrome.cast.AutoJoinPolicy.ORIGIN_SCOPED
    });

    context.addEventListener(
        cast.framework.CastContextEventType.SESSION_STATE_CHANGED,
        event => {
            if (
                event.sessionState === cast.framework.SessionState.SESSION_STARTED ||
                event.sessionState === cast.framework.SessionState.SESSION_RESUMED
            ) {
                preferredPlayback = 'cast';
            } else if (event.sessionState === cast.framework.SessionState.SESSION_ENDED) {
                preferredPlayback = 'local';
                activePlayback = sound ? 'local' : null;
                if (!sound) {
                    clearProgressTimer();
                    updatePlayPauseText('Play');
                    isPlaying = false;
                    isPaused = false;
                }
            }
        }
    );
}

function castAudio(trackIndex = currentTrack) {
    const session = getCastSession();
    const track = albumTracks[trackIndex];

    if (!track || !track.file) {
        console.error('Track data missing', track);
        return;
    }

    if (!session) {
        console.error('No cast session available');
        return;
    }

    stopLocalPlayback();

    const mediaInfo = new chrome.cast.media.MediaInfo(track.file, 'audio/mp3');
    mediaInfo.metadata = getAlbumMetadata(track.name);

    const request = new chrome.cast.media.LoadRequest(mediaInfo);
    request.queueData = buildCastQueueData(trackIndex);

    session.loadMedia(request)
        .then(() => {
            currentTrack = trackIndex;
            activePlayback = 'cast';
            castCompletionHandled = false;
            setPlaybackState('cast', true);
            attachCastMediaListener(session.getMediaSession(), track.name);
        })
        .catch(err => console.error('Failed to load media on cast device', err));
}

document.addEventListener('DOMContentLoaded', () => {

    if (albumPath) {
        fetchAlbumData(albumPath);
    }

    const previousTrackButton = document.querySelector('button[aria-label="Previous Track"]');
    const nextTrackButton = document.querySelector('button[aria-label="Next Track"]');
    const castButton = document.getElementById('cast-button');
    const optionsButton = document.getElementById('player-options-button');
    const optionsPanel = document.getElementById('player-options-panel');
    const options = optionsButton.parentElement;
    const tooltipToggle = document.getElementById('player-tooltip-toggle');
    const tooltipPreference = 'fradgifai.musicTooltips';
    let openedByHover = false;

    function setTooltipsEnabled(enabled) {
        playerContainer.dataset.tooltips = enabled ? 'on' : 'off';
        tooltipToggle.setAttribute('aria-pressed', String(enabled));
        tooltipToggle.dataset.tooltip = enabled ? 'Hide tooltips' : 'Show tooltips';
        updateControlReadouts();
    }

    try {
        setTooltipsEnabled(localStorage.getItem(tooltipPreference) === 'on');
    } catch {
        setTooltipsEnabled(false);
    }
    tooltipToggle.addEventListener('click', () => {
        const enabled = playerContainer.dataset.tooltips === 'off';
        setTooltipsEnabled(enabled);
        try {
            localStorage.setItem(tooltipPreference, enabled ? 'on' : 'off');
        } catch {
            // The toggle still works for this page when storage is unavailable.
        }
    });

    function setOptionsOpen(open, byHover = false) {
        openedByHover = byHover;
        optionsPanel.hidden = !open;
        optionsButton.setAttribute('aria-expanded', String(open));
    }

    options.addEventListener('pointerenter', event => {
        if (event.pointerType === 'mouse' && optionsPanel.hidden) {
            setOptionsOpen(true, true);
        }
    });
    options.addEventListener('pointerleave', event => {
        if (event.pointerType === 'mouse' && openedByHover) {
            setOptionsOpen(false);
        }
    });
    optionsPanel.addEventListener('focusin', event => {
        if (event.target.matches(':focus-visible')) {
            openedByHover = false;
        }
    });
    optionsButton.addEventListener('click', event => {
        if (event.pointerType !== 'mouse') {
            setOptionsOpen(optionsPanel.hidden);
        }
    });
    downloadAlbumButton.addEventListener('click', downloadAlbumZip);
    document.addEventListener('click', event => {
        if (!optionsPanel.hidden && !optionsButton.contains(event.target) &&
            !optionsPanel.contains(event.target)) {
            setOptionsOpen(false);
        }
    });
    document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && !event.defaultPrevented && !optionsPanel.hidden) {
            event.preventDefault();
            setOptionsOpen(false);
            optionsButton.focus();
        }
    });

    if (previousTrackButton) {
        previousTrackButton.addEventListener('click', () => previousTrack(albumTracks));
    }
    if (playPauseButton) {
        playPauseButton.addEventListener('click', togglePlayPause);
    }
    if (nextTrackButton) {
        nextTrackButton.addEventListener('click', () => nextTrack(albumTracks));
    }
    for (const [control, readout] of [[progressContainer, seekReadout], [volumeSlider, volumeReadout]]) {
        control.addEventListener('pointerenter', event => {
            if (event.pointerType !== 'touch') {
                hoveredReadout = readout;
                if (readout === seekReadout) {
                    seekPointerX = event.clientX;
                }
                updateControlReadouts();
            }
        });
        control.addEventListener('pointerleave', () => {
            if (hoveredReadout === readout) {
                hoveredReadout = null;
                if (readout === seekReadout) {
                    seekPointerX = null;
                }
                updateControlReadouts();
            }
        });
    }
    progressContainer.addEventListener('pointermove', event => {
        if (hoveredReadout === seekReadout && event.pointerType !== 'touch') {
            seekPointerX = event.clientX;
            updateSeekPreview(playbackTiming());
        }
    });
    volumeSlider.addEventListener('focus', () => {
        volumeFocused = volumeSlider.matches(':focus-visible');
        updateControlReadouts();
    });
    volumeSlider.addEventListener('blur', () => {
        volumeFocused = false;
        updateControlReadouts();
    });
    volumeSlider.addEventListener('input', event => {
        setVolume(event.target.value);
        updateControlReadouts();
    });
    if (castButton) {
        castButton.addEventListener('click', () => {
            const session = getCastSession();
            if (session) {
                preferredPlayback = 'cast';
                if (albumTracks.length) {
                    castAudio(currentTrack);
                }
            }
        });
    }

    if (progressContainer) {
        progressContainer.addEventListener('click', event => {
            if (activePlayback === 'cast') {
                const media = getCastMediaSession();
                const target = media && seekTarget(event.clientX, castTrackDuration(media));
                if (!target) {
                    return;
                }
                const seekRequest = new chrome.cast.media.SeekRequest();
                seekRequest.currentTime = target.time;
                media.seek(
                    seekRequest,
                    () => updateProgress(),
                    err => console.error('Failed to seek on cast device', err)
                );
                return;
            }

            const target = sound && seekTarget(event.clientX, sound.duration());
            if (!target) {
                return;
            }

            sound.seek(target.time);
            updateProgress();
        });
    }

    window.setInterval(() => {
        if (activePlayback === 'cast') {
            syncCastMediaState(getCastMediaSession());
        }
    }, 1000);
});
