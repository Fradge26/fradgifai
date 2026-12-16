(() => {
    let busy = false;
    const edited = new Set();

    async function update(card, fields, action) {
        if (busy) return;
        const discard = [...edited].some(item => item !== card || !('owner_response' in fields));
        if (discard && !confirm('Discard unsaved details when this page reloads?')) return;
        if (action === 'delete' && !confirm('Permanently delete this request and its votes?')) return;
        busy = true;
        const message = card.querySelector('[role=alert]');
        message.textContent = 'Saving...';
        try {
            const session = await fetch('/admin/', {redirect: 'error'});
            if (!session.ok) throw new Error();
            const {csrf_token} = await session.json();
            const response = await fetch(card.dataset.url + (action ? '/' + action : ''), {
                method: action ? 'POST' : 'PATCH',
                redirect: 'error',
                headers: {'X-CSRF-Token': csrf_token, 'Content-Type': 'application/json'},
                body: action ? undefined : JSON.stringify(fields)
            });
            if (!response.ok) {
                message.textContent = response.status === 400
                    ? 'Check the response and issue number.'
                    : 'Could not save. Refresh to check access and request status.';
                return;
            }
            location.reload();
        } catch {
            message.textContent = 'Unable to confirm changes. Refresh before trying again.';
        } finally {
            busy = false;
        }
    }

    for (const card of document.querySelectorAll('[data-url]')) {
        const form = card.querySelector('form');
        form.addEventListener('input', () => edited.add(card));
        form.addEventListener('submit', event => {
            event.preventDefault();
            const fields = Object.fromEntries(new FormData(form));
            if ('github_issue' in fields) fields.github_issue = Number(fields.github_issue) || null;
            update(card, fields);
        });
        for (const button of card.querySelectorAll('[data-action], [data-status]')) {
            button.addEventListener('click', () =>
                update(card, {status: button.dataset.status}, button.dataset.action));
        }
    }
})();
