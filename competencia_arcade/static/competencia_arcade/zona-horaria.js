(() => {
  const formulario = document.querySelector("[data-zona-form]");
  if (!formulario || typeof Intl === "undefined" || !Intl.DateTimeFormat) return;

  let detectada = "";
  try {
    detectada = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  } catch (error) {
    return;
  }
  if (!detectada || detectada === formulario.dataset.zonaActual) return;

  const token = formulario.querySelector('input[name="csrfmiddlewaretoken"]');
  if (!token) return;

  fetch(formulario.action, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": token.value },
    body: JSON.stringify({ zona_horaria: detectada }),
    credentials: "same-origin",
  })
    .then((respuesta) => {
      if (respuesta.ok) window.location.reload();
    })
    .catch(() => {});
})();
