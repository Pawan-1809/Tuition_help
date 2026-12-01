function initContactPair(pair) {
    const form = pair.closest('form');
    const fields = form.elements;
    const toggle = fields.same_as_phone;
    const block = pair.querySelector('.whatsapp-contact');
    const wrapper = pair.querySelector('.wa-field-wrapper');
    const country = fields.whatsapp_number_0;
    const number = fields.whatsapp_number_1;
    let separate = [country.value, number.value];
    let copying = false;

    function update() {
        const isTutor = !fields.role || fields.role.value === 'tutor';
        block.hidden = !isTutor;
        const same = isTutor && toggle.checked;
        if (same && !copying) separate = [country.value, number.value];
        if (same) {
            country.value = fields.phone_number_0.value;
            number.value = fields.phone_number_1.value;
        } else if (copying) {
            [country.value, number.value] = separate;
        }
        copying = same;
        country.disabled = number.disabled = !isTutor || same;
        wrapper.classList.toggle('wa-locked', same);
        if (window.jQuery) jQuery(country).trigger('change.select2');
    }
    form.addEventListener('change', update);
    fields.phone_number_1.addEventListener('input', update);
    if (window.jQuery) jQuery(fields.phone_number_0).on('change', update);
    update();
}
document.querySelectorAll('.contact-pair').forEach(initContactPair);
