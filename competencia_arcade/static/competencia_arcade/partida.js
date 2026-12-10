"use strict";
const frame = document.getElementById("arcade-frame");
const statusText = document.getElementById("score-status");
const retry = document.getElementById("score-retry");
const csrf = document.querySelector("#score-csrf input").value;
let answer = null, sending = false, finished = false;
async function save() {
  if (!answer || sending || finished) return;
  sending = true;
  retry.hidden = true;
  statusText.textContent = "Guardando resultado…";
  try {
    const response = await fetch(frame.dataset.save, {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-CSRFToken": csrf},
      credentials: "same-origin",
      body: JSON.stringify(answer),
    });
    if (response.redirected || response.status === 403) {
      statusText.textContent = "La sesión no permitió guardar el resultado. No recargues este intento.";
      return;
    }
    const data = await response.json();
    if (!response.ok) {
      statusText.textContent = data.error || "No se pudo guardar el resultado.";
      retry.hidden = response.status < 500;
      return;
    }
    if (!Number.isInteger(data.puntos)) throw Error("Sin puntaje en la respuesta");
    finished = true;
    statusText.textContent = "Guardado: " + data.puntos + " puntos. Resultado pendiente de revisión.";
  } catch {
    statusText.textContent = "No se pudo confirmar el guardado. Reintenta antes de cerrar esta página.";
    retry.hidden = false;
  } finally {
    sending = false;
  }
}
retry.addEventListener("click", save);
window.addEventListener("message", (event) => {
  if (event.source !== frame.contentWindow || event.origin !== "null" || answer !== null) return;
  const msg = event.data;
  if (!msg || msg.type !== "arcade:resultado" || msg.intento !== frame.dataset.attempt ||
      !Number.isInteger(msg.unidades) || !["fin", "manual"].includes(msg.motivo)) return;
  answer = {unidades: msg.unidades, motivo: msg.motivo};
  save();
});
