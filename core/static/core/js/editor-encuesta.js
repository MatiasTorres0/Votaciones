const surveyEditor = document.querySelector('[data-survey-editor]');
const categories = document.querySelector('.question-index');
const selectedCategory = categories?.querySelector('[aria-current="page"]');

if (selectedCategory && categories.scrollHeight > categories.clientHeight) {
    const outside = selectedCategory.getBoundingClientRect().bottom - categories.getBoundingClientRect().bottom;
    if (outside > 0) categories.scrollTop += outside + 4;
}

if (surveyEditor) {
    const addOption = surveyEditor.querySelector('[data-add-option]');
    const cards = surveyEditor.querySelector('[data-option-cards]');
    const template = surveyEditor.querySelector('[data-option-template]');
    const total = surveyEditor.querySelector('input[name$="-TOTAL_FORMS"]');
    const limit = Number(surveyEditor.querySelector('input[name$="-MAX_NUM_FORMS"]').value);

    addOption.hidden = false;
    addOption.disabled = Number(total.value) >= limit;

    addOption.addEventListener('click', () => {
        const index = Number(total.value);
        if (index >= limit) return;
        const draft = template.content.cloneNode(true);
        for (const field of draft.querySelectorAll('[name], [id], [for], [aria-describedby]')) {
            for (const attribute of ['name', 'id', 'for', 'aria-describedby']) {
                const value = field.getAttribute(attribute);
                if (value) field.setAttribute(attribute, value.replaceAll('__prefix__', String(index)));
            }
        }
        const input = draft.querySelector('input[type="text"]');
        cards.append(draft);
        cards.lastElementChild?.classList.add('is-revealed');
        total.value = index + 1;
        addOption.disabled = Number(total.value) >= limit;
        input.focus();
    });
}
