(() => {
    const prefetched = new Set();
    const progress = document.querySelector("[data-route-progress]");
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let submitting = false;

    const revealItems = [...document.querySelectorAll("[data-reveal]")];
    if (revealItems.length) {
        if (reducedMotion.matches || !("IntersectionObserver" in window)) {
            revealItems.forEach(item => item.classList.add("is-revealed"));
        } else {
            const revealObserver = new IntersectionObserver((entries, observer) => {
                for (const entry of entries) {
                    if (!entry.isIntersecting) continue;
                    entry.target.classList.add("is-revealed");
                    observer.unobserve(entry.target);
                }
            }, {rootMargin: "0px 0px -7% 0px", threshold: .08});
            revealItems.forEach(item => revealObserver.observe(item));
        }
    }

    const resetNavigation = () => {
        document.body.classList.remove("is-navigating");
        document.body.removeAttribute("aria-busy");
        if (progress) progress.removeAttribute("data-visible");
        submitting = false;
        for (const form of document.querySelectorAll("[data-submitting]")) {
            form.removeAttribute("data-submitting");
            form.removeAttribute("aria-busy");
        }
        for (const button of document.querySelectorAll("[data-pending]")) {
            button.removeAttribute("data-pending");
            button.removeAttribute("aria-disabled");
        }
    };

    const destination = (link) => {
        if (!(link instanceof HTMLAnchorElement) || link.dataset.noTransition !== undefined) return null;
        if (link.target && link.target !== "_self") return null;
        if (link.hasAttribute("download")) return null;
        const url = new URL(link.href, window.location.href);
        if (!["http:", "https:"].includes(url.protocol)) return null;
        if (url.origin !== window.location.origin) return null;
        if (url.pathname.startsWith("/admin/") || url.pathname.includes("/media/archivo/")) return null;
        if (url.pathname === window.location.pathname && url.search === window.location.search) return null;
        return url;
    };

    const prefetch = (link) => {
        if (reducedMotion.matches || navigator.connection?.saveData) return;
        const url = destination(link);
        if (!url || prefetched.has(url.href)) return;
        prefetched.add(url.href);
        const hint = document.createElement("link");
        hint.rel = "prefetch";
        hint.href = url.href;
        hint.as = "document";
        document.head.append(hint);
    };

    document.addEventListener("pointerover", (event) => {
        const link = event.target.closest("a[href]");
        if (link) prefetch(link);
    }, {passive: true});

    document.addEventListener("focusin", (event) => {
        const link = event.target.closest("a[href]");
        if (link) prefetch(link);
    });

    document.addEventListener("click", (event) => {
        if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
            return;
        }
        const link = event.target.closest("a[href]");
        if (!link || !destination(link)) return;
        document.body.classList.add("is-navigating");
        progress?.setAttribute("data-visible", "");
    });

    document.addEventListener("submit", (event) => {
        if (event.defaultPrevented) return;
        const form = event.target;
        if (!(form instanceof HTMLFormElement) || form.target && form.target !== "_self") return;
        if (form.hasAttribute("data-submitting")) {
            event.preventDefault();
            return;
        }
        form.setAttribute("data-submitting", "");
        form.setAttribute("aria-busy", "true");
        const submitter = event.submitter;
        if (submitter instanceof HTMLButtonElement) {
            submitter.setAttribute("data-pending", "");
            submitter.setAttribute("aria-disabled", "true");
        }
        document.body.classList.add("is-navigating");
        progress?.setAttribute("data-visible", "");
    });

    window.addEventListener("pageshow", resetNavigation);
    window.addEventListener("pagehide", () => {
        document.body.classList.add("is-navigating");
    });
})();
