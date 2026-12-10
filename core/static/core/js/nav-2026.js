(() => {
    const boton = document.querySelector("[data-nav-toggle]");
    const panel = document.querySelector("[data-nav-panel]");
    if (!boton || !panel) return;

    const estaAbierto = () => boton.getAttribute("aria-expanded") === "true";

    const aplicar = (abierto) => {
        boton.setAttribute("aria-expanded", String(abierto));
        boton.setAttribute("aria-label", abierto ? "Cerrar menú de navegación" : "Abrir menú de navegación");
        panel.classList.toggle("is-open", abierto);
    };

    boton.addEventListener("click", () => aplicar(!estaAbierto()));

    document.addEventListener("keydown", (evento) => {
        if (evento.key !== "Escape" || !estaAbierto()) return;
        aplicar(false);
        boton.focus();
    });

    document.addEventListener("click", (evento) => {
        if (!estaAbierto() || panel.contains(evento.target) || boton.contains(evento.target)) return;
        aplicar(false);
    });

    panel.addEventListener("click", (evento) => {
        if (evento.target.closest("a")) aplicar(false);
    });

    const escritorio = window.matchMedia("(min-width: 901px)");
    escritorio.addEventListener("change", (evento) => {
        if (evento.matches) aplicar(false);
    });
})();
