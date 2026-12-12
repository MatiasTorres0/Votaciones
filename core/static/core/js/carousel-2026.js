(() => {
    const carousel = document.querySelector("[data-carousel]");
    if (!carousel) return;

    const slides = [...carousel.querySelectorAll("[data-carousel-slide]")];
    const dots = [...carousel.querySelectorAll("[data-carousel-dot]")];
    const previous = carousel.querySelector("[data-carousel-prev]");
    const next = carousel.querySelector("[data-carousel-next]");
    const toggle = carousel.querySelector("[data-carousel-toggle]");
    const status = carousel.querySelector("[data-carousel-status]");
    const progress = carousel.querySelector("[data-carousel-progress]");
    if (slides.length < 2) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const interval = Number(carousel.dataset.autoplay) || 7000;
    let active = 0;
    let timer = 0;
    let userPaused = reducedMotion.matches;
    let hovered = false;
    let focused = false;
    let visible = true;
    let swipeStart = null;
    const isPaused = () => userPaused || hovered || focused || reducedMotion.matches || document.hidden || !visible;

    const updateProgress = () => {
        if (!progress) return;
        progress.removeAttribute("data-running");
        void progress.offsetWidth;
        if (!isPaused()) progress.setAttribute("data-running", "");
    };

    const schedule = () => {
        window.clearTimeout(timer);
        if (isPaused()) return;
        timer = window.setTimeout(() => goTo(active + 1), interval);
        updateProgress();
    };

    const stopProgress = () => {
        window.clearTimeout(timer);
        progress?.removeAttribute("data-running");
    };

    function goTo(index, userInitiated = false) {
        active = (index + slides.length) % slides.length;
        slides.forEach((slide, position) => {
            const selected = position === active;
            slide.classList.toggle("is-active", selected);
            slide.setAttribute("aria-hidden", String(!selected));
            slide.inert = !selected;
        });
        dots.forEach((dot, position) => {
            const selected = position === active;
            dot.classList.toggle("is-active", selected);
            dot.setAttribute("aria-selected", String(selected));
            dot.tabIndex = selected ? 0 : -1;
        });
        if (status) status.textContent = `Diapositiva ${active + 1} de ${slides.length}`;
        if (userInitiated) {
            userPaused = true;
            syncToggle();
        }
        schedule();
    }

    const syncToggle = () => {
        if (!toggle) return;
        toggle.setAttribute("aria-pressed", String(userPaused));
        toggle.setAttribute("aria-label", userPaused ? "Reanudar carrusel" : "Pausar carrusel");
        toggle.textContent = userPaused ? "▶" : "Ⅱ";
    };

    previous?.addEventListener("click", () => goTo(active - 1, true));
    next?.addEventListener("click", () => goTo(active + 1, true));
    toggle?.addEventListener("click", () => {
        userPaused = !userPaused;
        syncToggle();
        if (isPaused()) stopProgress();
        else schedule();
    });
    dots.forEach((dot, index) => dot.addEventListener("click", () => goTo(index, true)));

    carousel.addEventListener("keydown", event => {
        if (event.key === "ArrowLeft") {
            event.preventDefault();
            goTo(active - 1, true);
        } else if (event.key === "ArrowRight") {
            event.preventDefault();
            goTo(active + 1, true);
        } else if (event.key === "Home") {
            event.preventDefault();
            goTo(0, true);
        } else if (event.key === "End") {
            event.preventDefault();
            goTo(slides.length - 1, true);
        }
    });

    carousel.addEventListener("pointerenter", () => {
        hovered = true;
        stopProgress();
    });
    carousel.addEventListener("pointerleave", () => {
        hovered = false;
        schedule();
    });
    carousel.addEventListener("focusin", () => {
        focused = true;
        stopProgress();
    });
    carousel.addEventListener("focusout", event => {
        if (carousel.contains(event.relatedTarget)) return;
        focused = false;
        schedule();
    });

    carousel.addEventListener("pointerdown", event => {
        if (event.pointerType === "mouse") return;
        swipeStart = event.clientX;
    });
    carousel.addEventListener("pointerup", event => {
        if (swipeStart === null) return;
        const distance = event.clientX - swipeStart;
        swipeStart = null;
        if (Math.abs(distance) < 42) return;
        goTo(active + (distance < 0 ? 1 : -1), true);
    });

    const observer = new IntersectionObserver(([entry]) => {
        visible = entry.isIntersecting;
        if (visible) schedule();
        else stopProgress();
    }, {threshold: .18});
    observer.observe(carousel);

    document.addEventListener("visibilitychange", () => {
        if (document.hidden) stopProgress();
        else schedule();
    });
    reducedMotion.addEventListener("change", event => {
        userPaused = event.matches;
        syncToggle();
        schedule();
    });

    syncToggle();
    goTo(0);
})();
