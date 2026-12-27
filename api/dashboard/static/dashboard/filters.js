const $ = id => document.getElementById(id);
const canHover = matchMedia('(hover:hover)');

const normalize = text => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().trim();
const optionsOf = picker => [...picker.querySelectorAll('input[type=checkbox]')];

export function moveThumbs() {
  document.querySelectorAll('.periods').forEach(box => {
    const selected = box.querySelector(':checked + span');
    const thumb = box.querySelector('.thumb');
    const left = selected.getBoundingClientRect().left - box.getBoundingClientRect().left + box.scrollLeft;
    thumb.style.width = `${selected.offsetWidth}px`;
    thumb.style.transform = `translateX(${left}px)`;
  });
}

function labelPicker(picker) {
  const selected = optionsOf(picker).filter(input => input.checked);
  const {label, plural} = picker.dataset;
  const [first] = selected;
  const text = selected.length > 1 ? `${selected.length} ${plural}` : first?.nextElementSibling.textContent ?? label;
  const summary = picker.querySelector('summary');
  summary.firstElementChild.textContent = text;
  summary.setAttribute('aria-label', `${label}: ${text}`);
  summary.classList.toggle('set', selected.length > 0);
  picker.querySelector('[data-uncheck]').disabled = !selected.length;
}

function searchPicker(picker) {
  const text = normalize(picker.querySelector('[type=search]').value);
  picker.querySelectorAll('.choice-group').forEach(group => {
    const labels = [...group.querySelectorAll('label')];
    labels.forEach(label => { label.hidden = !normalize(label.textContent).includes(text); });
    group.hidden = labels.every(label => label.hidden);
  });
  picker.querySelector('.none').hidden = Boolean(picker.querySelector('.choice-group:not([hidden])'));
}

function labelAmount() {
  const {low, high} = $('filters').elements;
  const labels = $('slider').dataset.labels.split('|');
  const last = Number(high.max);
  const [from, to] = [Number(low.value), Number(high.value)];
  $('slider').style.setProperty('--lo', from / last);
  $('slider').style.setProperty('--hi', to / last);
  low.setAttribute('aria-valuetext', labels[from]);
  high.setAttribute('aria-valuetext', labels[to]);

  const range = from ? `${labels[from]} a ${labels[to]}` : `até ${labels[to]}`;
  const open = from ? `desde ${labels[from]}` : 'Qualquer';
  $('amount-label').textContent = to === last ? open : range;
}

function keepRangeOrder(changed) {
  const {low, high} = $('filters').elements;
  if (changed === low) low.value = Math.min(low.value, high.value - 1);
  if (changed === high) high.value = Math.max(high.value, Number(low.value) + 1);
}

function closePickers(except) {
  document.querySelectorAll('.picker[open]').forEach(picker => {
    if (picker !== except) picker.open = false;
  });
}

export function refreshFilters() {
  moveThumbs();
  labelAmount();
}

export function filterUrl(form) {
  const data = new FormData(form);
  if (data.get('period') !== 'custom') ['start', 'end'].forEach(name => data.delete(name));
  if (data.get('low') === form.elements.low.min) data.delete('low');
  if (data.get('high') === form.elements.high.max) data.delete('high');
  const filled = [...data].filter(([, value]) => value);
  return `${form.action}?${new URLSearchParams(filled)}`;
}

export function syncFilters(page) {
  document.querySelectorAll('.picker').forEach(picker => {
    const updated = page.getElementById(picker.id);
    const values = [picker, updated].map(item => optionsOf(item).map(input => input.value).join());
    if (values[0] !== values[1]) {
      picker.querySelector('.choices').replaceWith(updated.querySelector('.choices'));
      searchPicker(picker);
    }
    labelPicker(picker);
  });
  if (!$('period-custom').checked) ['start', 'end'].forEach(id => { $(id).value = page.getElementById(id).value; });
  $('clear').replaceWith(page.getElementById('clear'));
}

export function watchFilters({onChange, onTyping}) {
  const isFilter = target => target.name && target.closest('#filters');
  const isTyping = target => ['search', 'range'].includes(target.type);

  document.addEventListener('change', event => {
    const {target} = event;
    if (!isFilter(target) || isTyping(target) || !target.form.checkValidity()) return;
    if (target.name === 'category') target.form.querySelectorAll('[name=origin]').forEach(input => input.remove());
    const picker = target.closest('.picker');
    if (picker) labelPicker(picker);
    moveThumbs();
    onChange(target.form);
  });

  document.addEventListener('input', event => {
    const {target} = event;
    if (target.matches('.picker [type=search]')) searchPicker(target.closest('.picker'));
    if (!isFilter(target) || !isTyping(target)) return;
    if (target.type === 'range') {
      keepRangeOrder(target);
      labelAmount();
    }
    onTyping(target.form);
  });

  document.addEventListener('submit', event => {
    if (event.target.id !== 'filters') return;
    event.preventDefault();
    onChange(event.target);
  });

  document.addEventListener('click', event => {
    const button = event.target.closest('[data-uncheck]');
    if (!button) return;
    const picker = button.closest('.picker');
    const [first] = optionsOf(picker);
    optionsOf(picker).forEach(input => { input.checked = false; });
    picker.querySelector('[type=search]').focus();
    first.dispatchEvent(new Event('change', {bubbles: true}));
  });

  document.addEventListener('toggle', event => {
    if (!event.target.matches?.('.picker')) return;
    const search = event.target.querySelector('[type=search]');
    if (event.target.open) {
      if (canHover.matches) search.focus();
      return;
    }
    search.value = '';
    searchPicker(event.target);
  }, true);

  document.addEventListener('keydown', event => {
    const picker = event.target.closest('.picker[open]');
    if (!picker) return;
    if (event.key === 'Enter' && event.target.type === 'search') event.preventDefault();
    if (event.key === 'Escape') {
      picker.querySelector('summary').focus();
      picker.open = false;
    }
  });

  document.addEventListener('pointerdown', event => closePickers(event.target.closest('.picker')));
  document.addEventListener('focusin', event => closePickers(event.target.closest('.picker')));
}
