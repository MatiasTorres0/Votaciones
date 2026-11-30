(() => {
    const root = document.documentElement;
    const systemTheme = window.matchMedia('(prefers-color-scheme: dark)');
    let control;

    function storedTheme() {
        try {
            const theme = localStorage.getItem('theme');
            return theme === 'dark' || theme === 'light' ? theme : 'auto';
        } catch {
            return 'auto';
        }
    }

    let preference = storedTheme();

    function applyTheme() {
        const dark = preference === 'dark' || (preference === 'auto' && systemTheme.matches);
        root.dataset.theme = dark ? 'dark' : 'light';
        document.querySelectorAll('meta[name="theme-color"]').forEach(meta => {
            meta.content = dark ? '#1c1c19' : '#ffffff';
        });
        if (control) {
            control.setAttribute('aria-pressed', String(dark));
            control.title = dark ? 'Activar modo claro' : 'Activar modo oscuro';
        }
    }

    applyTheme();
    systemTheme.addEventListener('change', applyTheme);
    window.addEventListener('storage', event => {
        if (event.key === 'theme' || event.key === null) {
            preference = storedTheme();
            applyTheme();
        }
    });

    document.addEventListener('DOMContentLoaded', () => {
        control = document.querySelector('[data-theme-control]');
        if (!control) return;
        control.addEventListener('click', () => {
            preference = root.dataset.theme === 'dark' ? 'light' : 'dark';
            try {
                localStorage.setItem('theme', preference);
            } catch {
                // The preference still applies to this page if storage is unavailable.
            }
            applyTheme();
        });
        applyTheme();
        control.hidden = false;
    });
})();
