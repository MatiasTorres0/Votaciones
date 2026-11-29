const mediaType = document.querySelector('select[name="tipo_media"]');

for (const swatch of document.querySelectorAll('[data-option-color]')) {
    const color = swatch.dataset.optionColor;
    if (/^#[\da-f]{6}$/i.test(color)) {
        swatch.style.setProperty('--result-color', color);
    }
}

if (mediaType) {
    const fields = {
        LOCAL: document.querySelector('[data-field="archivo"]'),
        YOUTUBE: document.querySelector('[data-field="url_youtube"]'),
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
