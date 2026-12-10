(() => {
    document.querySelectorAll("[data-dropdown]").forEach((menu) => {
        const trigger = menu.querySelector("[data-dropdown-trigger]");
        const panel = menu.querySelector("[data-dropdown-panel]");
        if (!trigger || !panel) return;

        let temporizador = 0;
        let abiertoSoloPorHover = false;

        const abierto = () => trigger.getAttribute("aria-expanded") === "true";
        const opciones = () => Array.from(panel.querySelectorAll('[role="menuitem"]:not([aria-disabled="true"])'));

        const aplicar = (valor) => {
            trigger.setAttribute("aria-expanded", String(valor));
            menu.classList.toggle("is-open", valor);
        };

        const abrir = () => {
            window.clearTimeout(temporizador);
            aplicar(true);
        };

        const cerrar = (devolverFoco) => {
            window.clearTimeout(temporizador);
            abiertoSoloPorHover = false;
            aplicar(false);
            if (devolverFoco) trigger.focus();
        };

        const cerrarConRetardo = () => {
            window.clearTimeout(temporizador);
            temporizador = window.setTimeout(() => {
                if (!abiertoSoloPorHover || menu.contains(document.activeElement)) return;
                abiertoSoloPorHover = false;
                aplicar(false);
            }, 160);
        };

        trigger.addEventListener("click", () => {
            if (!abierto()) {
                abiertoSoloPorHover = false;
                abrir();
            } else if (abiertoSoloPorHover) {
                abiertoSoloPorHover = false; // El clic fija el menú abierto que trajo el hover.
            } else {
                cerrar(false);
            }
        });

        trigger.addEventListener("keydown", (evento) => {
            if (evento.key !== "ArrowDown" || abierto()) return;
            evento.preventDefault();
            abiertoSoloPorHover = false;
            abrir();
            const items = opciones();
            if (items.length) items[0].focus();
        });

        if (window.matchMedia("(hover: hover) and (pointer: fine)").matches) {
            menu.addEventListener("pointerenter", () => {
                if (abierto()) return;
                abrir();
                abiertoSoloPorHover = true;
            });
            menu.addEventListener("pointerleave", cerrarConRetardo);
        }

        document.addEventListener("keydown", (evento) => {
            if (!abierto()) return;
            if (evento.key === "Escape") {
                evento.preventDefault();
                cerrar(true);
                return;
            }
            const items = opciones();
            if (!items.length) return;
            const actual = items.indexOf(document.activeElement);
            if (evento.key === "ArrowDown") {
                evento.preventDefault();
                items[(actual + 1) % items.length].focus();
            } else if (evento.key === "ArrowUp") {
                evento.preventDefault();
                items[(actual <= 0 ? items.length : actual) - 1].focus();
            } else if (evento.key === "Home") {
                evento.preventDefault();
                items[0].focus();
            } else if (evento.key === "End") {
                evento.preventDefault();
                items[items.length - 1].focus();
            }
        });

        document.addEventListener("click", (evento) => {
            if (!abierto() || menu.contains(evento.target)) return;
            cerrar(false);
        });

        panel.addEventListener("click", (evento) => {
            if (evento.target.closest('a[role="menuitem"]')) cerrar(false);
        });

        menu.addEventListener("focusout", (evento) => {
            if (!menu.contains(evento.relatedTarget)) cerrar(false);
        });
    });
})();
