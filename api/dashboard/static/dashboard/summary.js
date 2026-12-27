const COUNT_DURATION = 800;
const MOVE_DURATION = 600;
const EASING = 'cubic-bezier(.22,.9,.28,1)';
const BAR_PROPERTIES = ['--w', '--h', '--b'];

const $ = id => document.getElementById(id);
const reducedMotion = matchMedia('(prefers-reduced-motion:reduce)');
const darkScheme = matchMedia('(prefers-color-scheme:dark)');
const tip = $('tip');

let countFrame;
let pendingRequest;
let currentColumn = -1;

const formatMoney = value => value.toLocaleString('pt-BR', {minimumFractionDigits: 2, maximumFractionDigits: 2});

function countTotal(from) {
  const total = $('total');
  const target = Number(total.dataset.value);
  const finalText = total.textContent;
  cancelAnimationFrame(countFrame);
  if (reducedMotion.matches || from === target) return;

  const start = performance.now();
  const step = now => {
    const progress = Math.min(1, Math.max(0, (now - start) / COUNT_DURATION));
    const eased = 1 - (1 - progress) ** 4;
    total.textContent = progress === 1 ? finalText : formatMoney(from + (target - from) * eased);
    if (progress < 1) countFrame = requestAnimationFrame(step);
  };
  step(start);
}

function moveThumb() {
  const selected = document.querySelector('[name=period]:checked + span');
  const box = document.querySelector('.periods');
  const thumb = box.querySelector('.thumb');
  const left = selected.getBoundingClientRect().left - box.getBoundingClientRect().left + box.scrollLeft;
  thumb.style.width = `${selected.offsetWidth}px`;
  thumb.style.transform = `translateX(${left}px)`;
}

function snapshot() {
  const states = new Map();
  document.querySelectorAll('#summary [data-key]').forEach(node => {
    const values = BAR_PROPERTIES.map(name => [name, node.style.getPropertyValue(name)]);
    states.set(node.dataset.key, {values, top: node.offsetTop});
  });
  return states;
}

function animateFrom(states) {
  if (reducedMotion.matches) return;

  const kept = [...document.querySelectorAll('#summary [data-key]')].filter(node => states.has(node.dataset.key));
  const targets = kept.map(node => {
    const {values} = states.get(node.dataset.key);
    const target = values.map(([name]) => [name, node.style.getPropertyValue(name)]);
    node.classList.add('kept');
    values.forEach(([name, value]) => node.style.setProperty(name, value));
    return target;
  });
  $('summary').getBoundingClientRect();
  kept.forEach((node, index) => {
    targets[index].forEach(([name, value]) => node.style.setProperty(name, value));
    const distance = states.get(node.dataset.key).top - node.offsetTop;
    if (distance && node.matches('.row, .change')) {
      node.animate(
        [{transform: `translateY(${distance}px)`}, {transform: 'none'}],
        {duration: MOVE_DURATION, easing: EASING}
      );
    }
  });
}

function showTable(visible) {
  $('chart').hidden = visible;
  $('chart-table').hidden = !visible;
  const button = $('as-table');
  button.hidden = false;
  button.textContent = visible ? 'Ver gráfico' : 'Ver tabela';
  button.setAttribute('aria-pressed', visible);
}

function replaceContent(page) {
  const focused = document.activeElement?.id;
  const total = Number($('total').dataset.value);
  const tableVisible = !$('chart-table').hidden;
  const thumbStyle = document.querySelector('.thumb').style.cssText;
  const states = snapshot();

  hideTip();
  currentColumn = -1;
  $('filters').replaceWith(page.getElementById('filters'));
  $('summary').replaceWith(page.getElementById('summary'));

  const thumb = document.querySelector('.thumb');
  thumb.style.cssText = thumbStyle;
  thumb.getBoundingClientRect();
  moveThumb();
  showTable(tableVisible);
  animateFrom(states);
  countTotal(total);
  if (focused) $(focused)?.focus({preventScroll: true});
}

async function load(url, {remember = true} = {}) {
  pendingRequest?.abort();
  const request = pendingRequest = new AbortController();
  $('summary').setAttribute('aria-busy', 'true');
  try {
    const response = await fetch(url, {signal: request.signal});
    const page = new DOMParser().parseFromString(await response.text(), 'text/html');
    if (!response.ok || !page.getElementById('summary')) {
      location.assign(url);
      return;
    }
    if (remember) history.pushState(null, '', url);
    replaceContent(page);
  } catch (error) {
    if (error.name === 'AbortError') return;
    $('summary').removeAttribute('aria-busy');
    $('failure').hidden = false;
    console.error(error);
  }
}

function filterUrl(form) {
  const data = new FormData(form);
  if (data.get('period') !== 'custom') ['start', 'end'].forEach(name => data.delete(name));
  const filled = [...data].filter(([, value]) => value);
  return `${form.action}?${new URLSearchParams(filled)}`;
}

function showTip(value, label, x, y) {
  tip.firstElementChild.textContent = value;
  tip.lastElementChild.textContent = label;
  const {offsetWidth: width, offsetHeight: height} = tip;
  const left = Math.max(8, Math.min(innerWidth - width - 8, x - width / 2));
  const top = y - height - 12 < 8 ? y + 18 : y - height - 12;
  tip.style.transform = `translate(${left}px,${top}px)`;
  tip.classList.add('show');
}

function hideTip() {
  tip.classList.remove('show');
}

function markColumn(index) {
  const columns = $('columns');
  const slots = [...columns.children];
  currentColumn = index < 0 ? -1 : Math.max(0, Math.min(slots.length - 1, index));
  columns.classList.toggle('active', currentColumn >= 0);
  slots.forEach((slot, position) => slot.classList.toggle('on', position === currentColumn));
  if (currentColumn < 0) {
    hideTip();
    return;
  }
  const {left, width, top} = slots[currentColumn].firstElementChild.getBoundingClientRect();
  const {tipValue, tipLabel} = slots[currentColumn].dataset;
  showTip(tipValue, tipLabel, left + width / 2, top);
}

function isDark() {
  return (document.documentElement.dataset.theme || (darkScheme.matches ? 'dark' : 'light')) === 'dark';
}

function updateThemeLabel() {
  $('theme').textContent = isDark() ? 'Tema claro' : 'Tema escuro';
}

document.addEventListener('change', event => {
  const form = event.target.closest('#filters');
  if (!form || !form.checkValidity()) return;
  if (event.target.name === 'category') form.elements.description.value = '';
  moveThumb();
  load(filterUrl(form));
});

document.addEventListener('submit', event => {
  if (event.target.id !== 'filters') return;
  event.preventDefault();
  load(filterUrl(event.target));
});

document.addEventListener('click', event => {
  const link = event.target.closest('a[data-filter]');
  if (link && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
    event.preventDefault();
    load(link.href);
  }
  if (event.target.id === 'as-table') showTable($('chart-table').hidden);
});

document.addEventListener('pointermove', event => {
  const plot = event.target.closest('#plot');
  if (plot) {
    const {left, width} = plot.getBoundingClientRect();
    markColumn(Math.max(0, Math.floor((event.clientX - left) / width * $('columns').children.length)));
    return;
  }
  if (currentColumn >= 0) markColumn(-1);
  const row = event.target.closest('[data-tip-value]');
  if (row) showTip(row.dataset.tipValue, row.dataset.tipLabel, event.clientX, event.clientY);
  else hideTip();
});

document.addEventListener('focusin', event => {
  if (!event.target.matches('a[data-tip-value]:focus-visible')) return;
  const {left, width, top} = event.target.getBoundingClientRect();
  showTip(event.target.dataset.tipValue, event.target.dataset.tipLabel, left + width / 2, top);
});

document.addEventListener('focusout', event => {
  if (event.target.id === 'plot') markColumn(-1);
  hideTip();
});

document.addEventListener('keydown', event => {
  if (event.target.id !== 'plot') return;
  const move = {ArrowRight: 1, ArrowLeft: -1}[event.key];
  if (move) {
    event.preventDefault();
    markColumn(Math.max(0, currentColumn + move));
  }
  if (event.key === 'Escape') markColumn(-1);
});

$('theme').addEventListener('click', () => {
  const theme = isDark() ? 'light' : 'dark';
  document.documentElement.dataset.theme = theme;
  localStorage.setItem('theme', theme);
  updateThemeLabel();
});

darkScheme.addEventListener('change', updateThemeLabel);
addEventListener('popstate', () => load(location.href, {remember: false}));
addEventListener('resize', moveThumb);

$('theme').hidden = false;
updateThemeLabel();
showTable(false);
moveThumb();
countTotal(0);
