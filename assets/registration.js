(() => {
  const id = document.getElementById('id_national');
  const birth = document.getElementById('id_birth');
  const gender = document.getElementById('id_gender');
  const feedback = document.getElementById('id-feedback');
  const text = (ar, en) => document.documentElement.lang === 'en' ? en : ar;
  function update(complete) {
    const digits = id.value.trim().replace(/[٠-٩۰-۹]/g, c => String(c.charCodeAt(0) & 15));
    birth.value = gender.value = feedback.textContent = '';
    if (!digits && !complete) return;
    if (!/^\d{14}$/.test(digits)) {
      if (complete || digits.length >= 14 || /\D/.test(digits))
        feedback.textContent = text('أدخل ١٤ رقمًا فقط دون مسافات أو حروف.', 'Enter exactly 14 digits.');
      return;
    }
    if (!/^[23]/.test(digits)) {
      feedback.textContent = text('يجب أن يبدأ الرقم القومي بالرقم ٢ أو ٣.', 'Start with 2 or 3.');
      return;
    }
    const iso = (digits[0] === '2' ? '19' : '20') + digits.slice(1,3) + '-' + digits.slice(3,5) + '-' + digits.slice(5,7);
    const date = new Date(iso + 'T00:00:00Z');
    if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0,10) !== iso || iso >= id.dataset.today) {
      feedback.textContent = text('راجع تاريخ الميلاد داخل الرقم القومي. يجب أن يكون تاريخًا صحيحًا قبل اليوم.', 'The ID must contain a valid date before today.');
      return;
    }
    birth.value = iso;
    gender.value = Number(digits[12]) % 2 ? 'M' : 'F';
  }
  id.addEventListener('input', () => {
    const error = document.getElementById('id_national_error');
    if (error) error.hidden = true;
    id.removeAttribute('aria-invalid');
    update(false);
  });
  id.addEventListener('blur', () => update(true));
  update(false);
  if (id.hasAttribute('aria-invalid')) feedback.textContent = '';
})();
