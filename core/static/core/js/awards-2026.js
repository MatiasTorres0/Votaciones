for (const swatch of document.querySelectorAll('[data-option-color]')) {
    const color = swatch.dataset.optionColor;
    if (/^#[\da-f]{6}$/i.test(color)) {
        swatch.style.setProperty('--result-color', color);
    }
}

function configurarCamposMultimedia(contenedor) {
    for (const mediaType of contenedor.querySelectorAll('select[name="tipo_media"]')) {
        const fields = {
            LOCAL: mediaType.form.querySelector('[data-field="archivo"]'),
            YOUTUBE: mediaType.form.querySelector('[data-field="url_youtube"]'),
        };

        const updateMediaFields = () => {
            for (const [type, field] of Object.entries(fields)) {
                const visible = type === mediaType.value || field.classList.contains('field-invalid');
                field.hidden = !visible;
                field.querySelector('input').disabled = !visible;
            }
        };

        mediaType.addEventListener('change', updateMediaFields);
        updateMediaFields();
    }
}

configurarCamposMultimedia(document);
