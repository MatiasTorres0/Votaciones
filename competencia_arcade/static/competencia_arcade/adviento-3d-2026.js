(() => {
    const stage = document.getElementById("houseStage");
    const canvas = document.getElementById("canvas3d");
    const dataNodes = [...document.querySelectorAll("[data-advent-day]")];
    if (!stage || !canvas || !window.THREE || !window.THREE.GLTFLoader || !dataNodes.length) return;

    const days = dataNodes.map((node) => ({
        number: Number(node.dataset.adventDay),
        unlocked: node.dataset.adventUnlocked === "true",
        playable: node.dataset.adventPlayable === "true",
        title: node.dataset.adventTitle || "Contenido por confirmar",
        date: node.dataset.adventDate || "",
        status: node.dataset.adventStatus || "",
        formId: node.dataset.adventForm || "",
    }));
    const today = Number(stage.dataset.today || 0);
    const houseUrl = stage.dataset.houseUrl;
    const dialog = document.querySelector("[data-advent-door-dialog]");
    const panButton = document.querySelector("[data-advent-pan]");
    const resetButton = document.querySelector("[data-advent-reset]");
    const numbersButton = document.querySelector("[data-advent-numbers]");
    const zoomInButton = document.querySelector("[data-advent-zoom-in]");
    const zoomOutButton = document.querySelector("[data-advent-zoom-out]");
    const loading = document.querySelector("[data-advent-loading]");
    const hoverTip = document.querySelector("[data-advent-hover]");
    const list = document.querySelector("[data-advent-list]");
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    document.querySelector("[data-advent-today-link]")?.addEventListener("click", () => {
        if (list) list.open = true;
    });

    const fail = () => {
        stage.classList.add("is-unavailable");
        if (loading) loading.textContent = "La vista 3D no está disponible. Usa la lista de puertas.";
        if (list) list.open = true;
    };

    let renderer;
    try {
        renderer = new THREE.WebGLRenderer({canvas, antialias: true, alpha: true, powerPreference: "high-performance"});
    } catch {
        fail();
        return;
    }

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2(0x10261d, 0.022);
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 120);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.outputEncoding = THREE.sRGBEncoding;

    scene.add(new THREE.AmbientLight(0xffe6c0, .72));
    const moon = new THREE.DirectionalLight(0xffedc8, .9);
    moon.position.set(-10, 16, 12);
    moon.castShadow = true;
    moon.shadow.mapSize.set(768, 768);
    scene.add(moon);
    const warm = new THREE.PointLight(0xffb84d, 1.35, 24);
    warm.position.set(5, 4, 8);
    scene.add(warm);
    const fill = new THREE.PointLight(0x75b890, .55, 22);
    fill.position.set(-8, 3, -6);
    scene.add(fill);

    const houseGroup = new THREE.Group();
    scene.add(houseGroup);
    const interactive = [];
    const slots = new Map();
    let showNumbers = true;
    let panMode = false;
    let sceneVisible = true;
    let loaded = false;

    const numberTexture = (day, unlocked) => {
        const pad = document.createElement("canvas");
        pad.width = 160;
        pad.height = 160;
        const ctx = pad.getContext("2d");
        const grad = ctx.createLinearGradient(18, 16, 142, 144);
        if (day === today) {
            grad.addColorStop(0, "#ff75bd");
            grad.addColorStop(1, "#b91e64");
        } else if (unlocked) {
            grad.addColorStop(0, "#ffe18a");
            grad.addColorStop(1, "#d89532");
        } else {
            grad.addColorStop(0, "#875342");
            grad.addColorStop(1, "#4d2925");
        }
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(80, 80, 66, 0, Math.PI * 2);
        ctx.fill();
        ctx.lineWidth = 9;
        ctx.strokeStyle = unlocked ? "#fff3cf" : "#c49a79";
        ctx.stroke();
        ctx.fillStyle = unlocked ? "#5b301a" : "#f4dfc4";
        ctx.font = "bold 68px Georgia, serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(String(day), 80, 84);
        const texture = new THREE.CanvasTexture(pad);
        texture.encoding = THREE.sRGBEncoding;
        return texture;
    };

    const createBadge = (day, position, rotationY, size) => {
        const group = new THREE.Group();
        group.position.copy(position);
        group.rotation.y = rotationY;
        const data = days.find((item) => item.number === day);
        const plaque = new THREE.Sprite(
            new THREE.SpriteMaterial({
                map: numberTexture(day, data?.unlocked),
                transparent: true,
                depthWrite: false,
            }),
        );
        plaque.scale.set(size, size, 1);
        plaque.renderOrder = 4;
        group.add(plaque);
        const hit = new THREE.Mesh(
            new THREE.BoxGeometry(size * 1.35, size * 1.35, .34),
            new THREE.MeshBasicMaterial({visible: false}),
        );
        hit.userData.day = day;
        group.add(hit);
        interactive.push(hit);
        houseGroup.add(group);
        slots.set(day, {group, plaque, size, day});
    };

    const addDoorMarkers = () => {
        const markerPositions = [
            [5.05, 2.85, -1.75], [5.05, 2.85, -0.20], [5.05, 2.85, 1.35],
            [5.05, 2.08, -1.75], [5.05, 2.08, -0.20], [5.05, 2.08, 1.35],
            [4.46, 2.75, -1.55], [4.46, 2.75, 0.35],
            [4.46, 2.02, -1.55], [4.46, 2.02, 0.35],
            [4.46, 1.30, -1.55], [4.46, 1.30, 0.35],
        ];
        days.forEach((day, index) => {
            if (index < markerPositions.length) {
                const [x, y, z] = markerPositions[index];
                createBadge(day.number, new THREE.Vector3(x, y, z), 0, .5);
            } else {
                createBadge(day.number, new THREE.Vector3(4.5, .88, 1.15), Math.PI / 2, .72);
            }
        });
    };

    const loader = new THREE.GLTFLoader();
    loader.load(houseUrl, (gltf) => {
        const model = gltf.scene;
        const bounds = new THREE.Box3().setFromObject(model);
        const center = bounds.getCenter(new THREE.Vector3());
        model.scale.setScalar(10);
        model.position.set(-center.x * 10, -bounds.min.y * 10, -center.z * 10);
        model.traverse((object) => {
            if (!object.isMesh) return;
            object.castShadow = true;
            object.receiveShadow = true;
        });
        houseGroup.add(model);
        addDoorMarkers();
        loaded = true;
        stage.classList.add("is-ready");
        if (loading) loading.hidden = true;
    }, undefined, (error) => {
        console.error("No se pudo cargar la casa 3D.", error);
        fail();
    });

    const snowCount = window.innerWidth < 600 ? 110 : 190;
    const snowGeometry = new THREE.BufferGeometry();
    const snowPositions = new Float32Array(snowCount * 3);
    for (let i = 0; i < snowCount; i++) {
        snowPositions[i * 3] = (Math.random() - .5) * 28;
        snowPositions[i * 3 + 1] = Math.random() * 16;
        snowPositions[i * 3 + 2] = (Math.random() - .5) * 28;
    }
    snowGeometry.setAttribute("position", new THREE.BufferAttribute(snowPositions, 3));
    const snow = new THREE.Points(
        snowGeometry,
        new THREE.PointsMaterial({color: 0xfff7ea, size: .1, transparent: true, opacity: .78}),
    );
    scene.add(snow);

    const initialRadius = stage.clientWidth < 520 ? 18.5 : 15.2;
    const cameraState = {
        theta: 1.08, phi: 1.12, radius: initialRadius,
        target: new THREE.Vector3(0, 3.65, 0),
        goalTheta: 1.08, goalPhi: 1.12, goalRadius: initialRadius,
        goalTarget: new THREE.Vector3(0, 3.65, 0),
    };
    const resetCamera = () => {
        cameraState.goalTheta = 1.08;
        cameraState.goalPhi = 1.12;
        cameraState.goalRadius = stage.clientWidth < 520 ? 18.5 : 15.2;
        cameraState.goalTarget.set(0, 3.65, 0);
    };

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let dragging = false;
    let moved = false;
    let previousX = 0;
    let previousY = 0;

    const resize = () => {
        const width = Math.max(1, stage.clientWidth);
        const height = Math.max(1, stage.clientHeight);
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        renderer.setSize(width, height, false);
    };
    new ResizeObserver(resize).observe(stage);
    resize();

    const setPointer = (event) => {
        const rect = canvas.getBoundingClientRect();
        pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    };
    const doorAtPointer = () => {
        raycaster.setFromCamera(pointer, camera);
        return raycaster.intersectObjects(interactive, false)[0]?.object.userData.day || 0;
    };

    const openDoor = (dayNumber) => {
        const day = days.find((item) => item.number === dayNumber);
        if (!day || !dialog || typeof dialog.showModal !== "function") return;
        dialog.querySelector("[data-modal-day]").textContent = String(day.number).padStart(2, "0");
        dialog.querySelector("[data-modal-title]").textContent = day.title;
        dialog.querySelector("[data-modal-status]").textContent = day.status;
        dialog.querySelector("[data-modal-date]").textContent = day.date;
        const submit = dialog.querySelector("[data-modal-submit]");
        submit.hidden = !day.playable || !day.formId;
        submit.dataset.form = day.formId;
        dialog.showModal();
    };

    canvas.addEventListener("contextmenu", (event) => event.preventDefault());
    canvas.addEventListener("pointerdown", (event) => {
        dragging = true;
        moved = false;
        previousX = event.clientX;
        previousY = event.clientY;
        canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove", (event) => {
        if (dragging) {
            const dx = event.clientX - previousX;
            const dy = event.clientY - previousY;
            if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
            previousX = event.clientX;
            previousY = event.clientY;
            if (panMode || event.shiftKey) {
                const speed = cameraState.goalRadius * .0013;
                const right = new THREE.Vector3(Math.cos(cameraState.theta), 0, -Math.sin(cameraState.theta));
                cameraState.goalTarget.addScaledVector(right, -dx * speed);
                cameraState.goalTarget.y = Math.max(.2, Math.min(7, cameraState.goalTarget.y + dy * speed));
            } else {
                cameraState.goalTheta -= dx * .0075;
                cameraState.goalPhi = Math.max(.25, Math.min(1.48, cameraState.goalPhi - dy * .0065));
            }
            return;
        }
        if (!loaded) return;
        setPointer(event);
        const day = doorAtPointer();
        if (hoverTip) {
            hoverTip.hidden = !day;
            if (day) hoverTip.textContent = `Día ${day}`;
        }
        canvas.style.cursor = day ? "pointer" : panMode ? "move" : "grab";
    });
    canvas.addEventListener("pointerup", (event) => {
        if (!dragging) return;
        dragging = false;
        if (moved || !loaded) return;
        setPointer(event);
        const day = doorAtPointer();
        if (day) openDoor(day);
    });
    canvas.addEventListener("pointerleave", () => {
        if (hoverTip) hoverTip.hidden = true;
    });
    canvas.addEventListener("wheel", (event) => {
        event.preventDefault();
        cameraState.goalRadius = Math.max(6.5, Math.min(26, cameraState.goalRadius + event.deltaY * .01));
    }, {passive: false});

    panButton?.addEventListener("click", () => {
        panMode = !panMode;
        panButton.setAttribute("aria-pressed", String(panMode));
        panButton.textContent = panMode ? "Modo cámara: mover" : "Modo cámara: rotar";
    });
    resetButton?.addEventListener("click", resetCamera);
    numbersButton?.addEventListener("click", () => {
        showNumbers = !showNumbers;
        slots.forEach((slot) => { slot.plaque.visible = showNumbers; });
        numbersButton.textContent = showNumbers ? "Ocultar números" : "Mostrar números";
    });
    zoomInButton?.addEventListener("click", () => { cameraState.goalRadius = Math.max(6.5, cameraState.goalRadius - 2); });
    zoomOutButton?.addEventListener("click", () => { cameraState.goalRadius = Math.min(26, cameraState.goalRadius + 2); });

    dialog?.addEventListener("click", (event) => {
        if (event.target === dialog) dialog.close();
    });
    dialog?.querySelector("[data-modal-close]")?.addEventListener("click", () => dialog.close());
    dialog?.querySelector("[data-modal-later]")?.addEventListener("click", () => dialog.close());
    dialog?.querySelector("[data-modal-submit]")?.addEventListener("click", (event) => {
        event.preventDefault();
        const form = document.getElementById(event.currentTarget.dataset.form);
        if (form) form.requestSubmit();
    });

    new IntersectionObserver(([entry]) => { sceneVisible = entry.isIntersecting; }).observe(stage);

    let last = performance.now();
    const animate = (now) => {
        requestAnimationFrame(animate);
        const delta = Math.min(32, now - last);
        last = now;
        if (!sceneVisible || document.hidden) return;

        cameraState.theta += (cameraState.goalTheta - cameraState.theta) * .1;
        cameraState.phi += (cameraState.goalPhi - cameraState.phi) * .1;
        cameraState.radius += (cameraState.goalRadius - cameraState.radius) * .1;
        cameraState.target.lerp(cameraState.goalTarget, .1);
        camera.position.x = cameraState.target.x + cameraState.radius * Math.sin(cameraState.phi) * Math.sin(cameraState.theta);
        camera.position.y = cameraState.target.y + cameraState.radius * Math.cos(cameraState.phi);
        camera.position.z = cameraState.target.z + cameraState.radius * Math.sin(cameraState.phi) * Math.cos(cameraState.theta);
        camera.lookAt(cameraState.target);

        if (!reducedMotion.matches) {
            const positions = snowGeometry.attributes.position;
            for (let i = 0; i < snowCount; i++) {
                let y = positions.getY(i) - .02 * (delta / 16);
                if (y < 0) y = 16;
                positions.setY(i, y);
            }
            positions.needsUpdate = true;
            const pulse = today ? 1 + Math.sin(now / 380) * .05 : 1;
            slots.forEach((slot) => {
                const scale = slot.day === today ? pulse : 1;
                const next = slot.group.scale.x + (scale - slot.group.scale.x) * .12;
                slot.group.scale.setScalar(next);
            });
        }
        renderer.render(scene, camera);
    };
    requestAnimationFrame(animate);
})();
