for (const section of document.querySelectorAll('details[data-latest-url]')) {
    const status = section.querySelector('.latest-media-status');
    const list = section.querySelector('ul');
    let loading = false;

    section.addEventListener('toggle', async () => {
        if (!section.open || loading) {
            return;
        }

        loading = true;
        list.hidden = true;
        status.textContent = 'Loading latest media…';
        try {
            const response = await fetch(section.dataset.latestUrl);
            if (!response.ok) {
                throw new Error('Latest media request failed');
            }
            const entries = await response.json();
            list.replaceChildren(...entries.map(({ text, href }) => {
                const item = document.createElement('li');
                const link = document.createElement('a');
                link.href = href;
                link.textContent = text;
                item.append(link);
                return item;
            }));
            list.hidden = !entries.length;
            status.textContent = entries.length ? '' : 'No recent items.';
        } catch {
            status.textContent = 'Could not load latest media. Reopen the section to retry.';
        } finally {
            loading = false;
        }
    });
}
