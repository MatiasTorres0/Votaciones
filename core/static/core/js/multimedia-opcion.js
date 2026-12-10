const mediaDialog = document.querySelector('[data-option-media-dialog]');

if (mediaDialog && typeof mediaDialog.showModal === 'function') {
    const body = mediaDialog.querySelector('[data-media-content]');
    const status = mediaDialog.querySelector('[data-media-status]');
    const fallback = mediaDialog.querySelector('[data-media-fallback]');
    const close = mediaDialog.querySelector('[data-media-close]');
    let currentLink;
    let requestNumber = 0;

    async function mostrarMultimedia(link, url, options = {}) {
        const number = ++requestNumber;
        status.hidden = false;
        status.textContent = options.method === 'POST' ? 'Guardando multimedia…' : 'Cargando multimedia…';
        fallback.hidden = true;
        mediaDialog.setAttribute('data-loading', '');
        body.setAttribute('aria-busy', 'true');

        try {
            const response = await fetch(url, {
                ...options,
                headers: {'X-Editor-Dialog': '1'},
            });
            if (!response.ok || response.redirected) throw new Error('Multimedia no disponible');
            const page = new DOMParser().parseFromString(await response.text(), 'text/html');
            const panel = page.querySelector('[data-media-panel]');
            if (!panel) throw new Error('Multimedia no disponible');

            if (number !== requestNumber) return;
            link.querySelector('[data-media-count]').textContent = panel.dataset.mediaTotal;
            if (!mediaDialog.open) return;
            body.replaceChildren(panel);
            configurarCamposMultimedia(body);
            status.hidden = true;
            if (options.method === 'POST') close.focus();
        } catch {
            if (number !== requestNumber || !mediaDialog.open) return;
            status.textContent = 'No pudimos mostrar la multimedia. Puedes abrirla en una página.';
            fallback.href = link.href;
            fallback.hidden = false;
        } finally {
            if (number === requestNumber) {
                body.removeAttribute('aria-busy');
                mediaDialog.removeAttribute('data-loading');
            }
        }
    }

    document.addEventListener('click', event => {
        const link = event.target.closest('[data-option-media]');
        if (!link || event.defaultPrevented || event.button !== 0 ||
            event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        currentLink = link;
        body.replaceChildren();
        mediaDialog.showModal();
        mostrarMultimedia(link, link.href);
    });

    body.addEventListener('submit', event => {
        const form = event.target.closest('[data-media-form]');
        if (!form || !currentLink) return;
        event.preventDefault();
        if (body.getAttribute('aria-busy') === 'true') return;
        const button = event.submitter;
        if (button) button.disabled = true;
        mostrarMultimedia(currentLink, form.action, {method: 'POST', body: new FormData(form)})
            .finally(() => {
                if (button) button.disabled = false;
            });
    });
}
