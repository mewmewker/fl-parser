const PAGE_SIZE = 30;
const number = new Intl.NumberFormat('ru-RU');
const labels = {
    'fl.ru': 'FL.ru', kwork: 'Kwork', 'freelance.ru': 'Freelance.ru',
    weblancer: 'Weblancer', freelancer: 'Freelancer.com', upwork: 'Upwork',
    workzilla: 'Workzilla', toptal: 'Toptal', '99designs': '99designs',
};
const fieldIds = {
    q: 'search', category: 'category-filter', source: 'source-filter', sort: 'sort-filter', budgetMin: 'budget-min',
    budgetMax: 'budget-max', currency: 'budget-currency',
};
const filterKeys = {
    q: 'filter_q', category: 'filter_category', source: 'filter_source', sort: 'filter_sort',
    budgetMin: 'filter_budget_min', budgetMax: 'filter_budget_max', currency: 'filter_currency',
};
const byId = id => document.getElementById(id);
const fields = Object.fromEntries(Object.entries(fieldIds).map(([name, id]) => [name, byId(id)]));
const chipButtons = [...document.querySelectorAll('[data-chip]')];
const orderList = byId('orders-container');
const more = byId('load-more');
const status = byId('status-text');
const refresh = byId('refresh-btn');
const savedSelect = byId('saved-searches');
const dialog = byId('save-dialog');
const mobileOptions = byId('mobile-options');
const feedUrl = document.body.dataset.feedUrl;

function readJSON(key, fallback) {
    try {
        return JSON.parse(localStorage.getItem(key)) ?? fallback;
    } catch {
        return fallback;
    }
}

function readSet(key) {
    const stored = readJSON(key, []);
    return new Set(Array.isArray(stored) ? stored : []);
}

const favorites = readSet('favorites');
const readOrders = readSet('read_ids');
let chips = readSet('active_chips');
let orders = [];
let offset = 0;
let total = 0;
let currentRequest;
let searchTimer;
let firstVisitCheck = true;
let waiting = true;
let feedRequest;

function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    const button = byId('theme-toggle');
    button.textContent = theme === 'dark' ? '☼' : '☾';
    button.setAttribute('aria-pressed', String(theme === 'dark'));
}

const preferredTheme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
applyTheme(localStorage.getItem('theme') || preferredTheme);
byId('theme-toggle').addEventListener('click', () => {
    const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    applyTheme(theme);
    localStorage.setItem('theme', theme);
});

function selectValue(select, value, label = value) {
    if (value && ![...select.options].some(option => option.value === value)) {
        select.add(new Option(label, value));
    }
    select.value = value;
}

function setFilters(values) {
    for (const [name, field] of Object.entries(fields)) {
        const value = values[name] ?? (name === 'sort' ? 'new' : '');
        if (field.tagName === 'SELECT') selectValue(field, value, labels[value] ?? value);
        else field.value = value;
    }
}

function getFilters() {
    return Object.fromEntries(Object.entries(fields).map(([name, field]) => [name, field.value]));
}

function renderChips() {
    for (const button of chipButtons) {
        button.setAttribute('aria-pressed', String(chips.has(button.dataset.chip)));
    }
}

function updateMobileOptions() {
    const values = getFilters();
    const active = [values.source, values.sort !== 'new', values.budgetMin, values.budgetMax, values.currency]
        .filter(Boolean).length;
    mobileOptions.textContent = active ? `Расширенные фильтры (${active})` : 'Расширенные фильтры';
}

mobileOptions.addEventListener('click', () => {
    const expanded = byId('filters').classList.toggle('show-options');
    mobileOptions.setAttribute('aria-expanded', String(expanded));
});

setFilters(Object.fromEntries(Object.entries(filterKeys).map(([name, key]) => [name, localStorage.getItem(key)])));
renderChips();
updateMobileOptions();

function orderDate(order) {
    return new Date(order.published_at || order.created_at);
}

function dateLabel(date) {
    const today = new Date();
    const yesterday = new Date();
    yesterday.setDate(yesterday.getDate() - 1);
    if (date.toDateString() === today.toDateString()) return 'Сегодня';
    if (date.toDateString() === yesterday.toDateString()) return 'Вчера';
    return date.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' });
}

function timeLabel(date) {
    const minutes = Math.max(0, Math.floor((Date.now() - date) / 60000));
    if (minutes === 0) return 'только что';
    if (minutes < 60) return `${minutes} мин назад`;
    if (minutes < 1440) return `${Math.floor(minutes / 60)} ч назад`;
    return date.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
}

function safeOrderLink(url) {
    try {
        const parsed = new URL(url);
        if (['https:', 'http:'].includes(parsed.protocol) && !parsed.username && !parsed.password) {
            return parsed.href;
        }
    } catch {
        return null;
    }
    return null;
}

function setFavorite(button, orderId) {
    const selected = favorites.has(orderId);
    button.textContent = selected ? '★' : '☆';
    button.title = selected ? 'Убрать из избранного' : 'В избранное';
    button.setAttribute('aria-label', button.title);
    button.setAttribute('aria-pressed', String(selected));
}

function renderOrder(order, date) {
    const card = element('article', 'order-card');
    card.classList.toggle('read', readOrders.has(order.id));
    const content = element('div', 'order-content');
    const heading = element('div', 'order-heading');
    heading.append(element('span', 'source-tag', labels[order.source] ?? order.source));
    const time = element('time', '', timeLabel(date));
    time.dateTime = date.toISOString();
    time.title = date.toLocaleString('ru-RU');
    heading.append(time);
    if (Date.now() - date < 3600000) heading.append(element('span', 'new-tag', 'Новый'));
    if (order.is_duplicate) heading.append(element('span', 'duplicate-tag', 'Дубль'));

    const title = element('h3', 'order-title');
    const href = safeOrderLink(order.url);
    if (href) {
        const link = element('a', '', order.title);
        link.href = href;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        const markRead = () => {
            if (readOrders.has(order.id)) return;
            readOrders.add(order.id);
            localStorage.setItem('read_ids', JSON.stringify([...readOrders]));
            card.classList.add('read');
            if (chips.has('hide-read')) loadOrders();
        };
        link.addEventListener('click', markRead);
        link.addEventListener('auxclick', event => { if (event.button === 1) markRead(); });
        title.append(link);
    } else {
        title.textContent = order.title;
    }
    content.append(heading, title);
    if (order.description) content.append(element('p', 'order-description', order.description));
    if (order.budget || order.category) {
        const meta = element('div', 'order-meta');
        if (order.budget) meta.append(element('span', 'budget', order.budget));
        if (order.category) meta.append(element('span', '', order.category));
        content.append(meta);
    }
    const favorite = element('button', 'fav-button');
    favorite.type = 'button';
    setFavorite(favorite, order.id);
    favorite.addEventListener('click', () => {
        if (favorites.has(order.id)) favorites.delete(order.id);
        else favorites.add(order.id);
        localStorage.setItem('favorites', JSON.stringify([...favorites]));
        setFavorite(favorite, order.id);
        if (chips.has('favorites')) loadOrders();
    });
    card.append(content, favorite);
    return card;
}

function showEmpty(title, description) {
    const empty = element('div', 'panel empty');
    empty.append(element('strong', '', title));
    if (description) empty.append(element('p', '', description));
    orderList.replaceChildren(empty);
}

function renderOrders() {
    if (orders.length === 0) {
        if (chips.has('favorites') && favorites.size === 0) {
            showEmpty('Избранное пока пусто', 'Нажмите звёздочку рядом с заказом, чтобы сохранить его.');
        } else if (waiting && Number(byId('metric-total').dataset.count || 0) === 0) {
            showEmpty('Идёт первый сбор заказов', 'Карточки появятся автоматически.');
        } else {
            showEmpty('Заказы не найдены', 'Попробуйте изменить поисковый запрос или сбросить фильтры.');
        }
        return;
    }
    const fragment = document.createDocumentFragment();
    let previousDay;
    for (const order of orders) {
        const date = orderDate(order);
        const day = date.toDateString();
        if (day !== previousDay) {
            fragment.append(element('h2', 'day-heading', dateLabel(date)));
            previousDay = day;
        }
        fragment.append(renderOrder(order, date));
    }
    orderList.replaceChildren(fragment);
}

async function getJSON(url, options) {
    const response = await fetch(url, { cache: 'no-store', ...options });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
}

function loadFeed() {
    feedRequest ??= getJSON(feedUrl);
    return feedRequest;
}

async function searchOrders(filters, signal) {
    if (!feedUrl) {
        return getJSON('/api/orders/search', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(filters), signal,
        });
    }

    const feed = await loadFeed();
    const words = filters.q.toLowerCase().split(/\s+/).filter(Boolean);
    const included = filters.include_ids && new Set(filters.include_ids);
    const excluded = new Set(filters.exclude_ids);
    const cutoff = Date.now() - 3600000;
    const matches = feed.orders.filter(order => {
        if (filters.source && order.source !== filters.source) return false;
        if (filters.category && order.category_group !== filters.category) return false;
        if (order.is_duplicate && !filters.include_duplicates) return false;
        if (included && !included.has(order.id) || excluded.has(order.id)) return false;
        if (filters.only_new && orderDate(order) < cutoff) return false;
        if (filters.with_budget && order.budget_min_num === null) return false;
        if (filters.budget_currency && order.budget_currency !== filters.budget_currency) return false;
        if (filters.budget_min !== null &&
            (order.budget_max_num === null || order.budget_max_num < filters.budget_min)) return false;
        if (filters.budget_max !== null &&
            (order.budget_min_num === null || order.budget_min_num > filters.budget_max)) return false;
        const searchable = [order.title, order.description, order.category].join(' ').toLowerCase();
        return words.every(word => searchable.includes(word));
    });
    if (filters.sort === 'old') matches.reverse();
    return {
        items: matches.slice(filters.offset, filters.offset + filters.limit),
        total: matches.length,
        updatedAt: feed.updated_at,
    };
}

function refreshTime(updatedAt) {
    const display = byId('last-update');
    if (feedUrl) {
        display.textContent = updatedAt
            ? 'Сбор заказов ' + new Date(updatedAt).toLocaleString('ru-RU', {
                day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
            })
            : 'Время сбора неизвестно';
    } else {
        display.textContent = 'Обновлено в ' + new Date().toLocaleTimeString('ru-RU', {
            hour: '2-digit', minute: '2-digit',
        });
    }
}

async function loadOrders({ append = false, silent = false } = {}) {
    if ((append || silent) && currentRequest) return;
    const values = getFilters();
    const minimum = values.budgetMin === '' ? null : Number(values.budgetMin);
    const maximum = values.budgetMax === '' ? null : Number(values.budgetMax);
    if (!byId('filters').checkValidity() || (minimum !== null && maximum !== null && minimum > maximum)) {
        currentRequest?.abort();
        currentRequest = null;
        more.hidden = true;
        refresh.disabled = false;
        orderList.setAttribute('aria-busy', 'false');
        status.textContent = 'Проверьте диапазон бюджета.';
        return;
    }

    currentRequest?.abort();
    const controller = new AbortController();
    currentRequest = controller;
    for (const [key, value] of Object.entries(values)) localStorage.setItem(filterKeys[key], value);
    localStorage.setItem('active_chips', JSON.stringify([...chips]));
    const filters = {
        q: values.q.trim(), category: values.category || null, source: values.source || null, sort: values.sort,
        budget_min: minimum, budget_max: maximum, budget_currency: values.currency || null,
        include_duplicates: chips.has('show-dups') || chips.has('favorites'),
        with_budget: chips.has('with-budget'), only_new: chips.has('new'),
        include_ids: chips.has('favorites') ? [...favorites] : null,
        exclude_ids: chips.has('hide-read') ? [...readOrders] : [],
        offset: append ? offset : 0, limit: PAGE_SIZE,
    };
    if (!silent) {
        orderList.setAttribute('aria-busy', 'true');
        status.textContent = 'Загружаем заказы…';
        refresh.disabled = true;
    }
    if (!append && !silent) more.hidden = true;
    more.disabled = true;

    try {
        const page = await searchOrders(filters, controller.signal);
        if (controller.signal.aborted) return;
        const previous = append ? new Set(orders.map(order => order.id)) : new Set();
        const incoming = page.items.filter(order => !previous.has(order.id));
        const nextOrders = append ? orders.concat(incoming) : incoming;
        const changed = !silent || JSON.stringify(orders) !== JSON.stringify(nextOrders);
        orders = nextOrders;
        offset = filters.offset + page.items.length;
        total = page.total;
        if (changed || !orders.length) renderOrders();
        more.hidden = !page.items.length || offset >= total;
        status.textContent = total > orders.length
            ? `Показано ${number.format(orders.length)} из ${number.format(total)}`
            : `Найдено: ${number.format(total)}`;
        refreshTime(page.updatedAt);
    } catch (error) {
        if (error.name === 'AbortError') return;
        if (!silent || !orders.length) {
            status.textContent = 'Не удалось загрузить заказы.';
            if (!orders.length) showEmpty('Лента недоступна', 'Нажмите «Обновить ленту», чтобы повторить.');
        }
    } finally {
        if (currentRequest === controller) {
            currentRequest = null;
            refresh.disabled = false;
            more.disabled = false;
            orderList.setAttribute('aria-busy', 'false');
        }
    }
}

function replaceOptions(select, options, placeholder) {
    const selected = select.value;
    select.replaceChildren(new Option(placeholder, ''));
    for (const [value, label] of options) select.add(new Option(label, value));
    selectValue(select, selected, labels[selected] ?? selected);
}

function renderCollector(row) {
    const item = element('li', 'collector-row');
    const name = element('span', 'collector-name', labels[row.source] ?? row.source);
    const statusLabels = {
        ok: `Карточек: ${number.format(row.cards_found)}`, error: 'Ошибка сбора',
        waiting: 'Ожидает сбора', disabled: 'Выключен',
    };
    const state = element('span', 'collector-state ' + row.status, statusLabels[row.status]);
    if (row.checked_at) state.title = 'Последняя проверка ' + new Date(row.checked_at).toLocaleString('ru-RU');
    item.append(name, state);
    return item;
}

function renderStats(data) {
    byId('metric-total').textContent = number.format(data.total);
    byId('metric-total').dataset.count = data.total;
    byId('metric-new').textContent = number.format(data.new_24h);
    replaceOptions(fields.category, Object.entries(data.categories ?? {}), 'Все категории');
    replaceOptions(fields.currency, data.currencies.map(code => [code, code]), 'Любая');
    const max = Math.max(1, ...data.by_day.map(day => day.count));
    const columns = data.by_day.map(day => {
        const cell = element('div', 'chart-column');
        const plot = element('div', 'chart-plot');
        const bar = element('div', day.count === 0 ? 'chart-bar zero' : 'chart-bar');
        bar.style.height = `${Math.round(day.count / max * 55)}px`;
        const [year, month, date] = day.date.split('-');
        const label = element('time', 'chart-date', `${date}.${month}`);
        label.dateTime = day.date;
        cell.title = `${date}.${month}.${year}: ${number.format(day.count)}`;
        plot.append(element('span', '', number.format(day.count)), bar);
        cell.append(plot, label);
        return cell;
    });
    byId('chart').replaceChildren(...columns);
}

async function loadMeta() {
    const visit = firstVisitCheck ? Number(localStorage.getItem('last_visit_ts')) : 0;
    const validVisit = visit > 0 && visit <= Date.now();
    const since = validVisit ? '?since=' + encodeURIComponent(new Date(visit).toISOString()) : '';
    let requests;
    if (feedUrl) {
        const feed = loadFeed();
        requests = [
            feed.then(data => ({
                ...data.stats,
                new_since: validVisit ? data.orders.filter(order =>
                    !order.is_duplicate && Date.parse(order.created_at) > visit
                ).length : 0,
            })),
            feed.then(data => data.collectors),
            feed.then(data => data.sources),
        ];
    } else {
        requests = [getJSON('/api/stats' + since), getJSON('/api/collectors'), getJSON('/api/sources')];
    }
    const [stats, collectors, sources] = await Promise.allSettled(requests);
    if (stats.status === 'fulfilled') {
        renderStats(stats.value);
        if (firstVisitCheck && stats.value.new_since > 0) {
            const badge = byId('missed-badge');
            badge.textContent = 'Добавлено с прошлого визита: ' + number.format(stats.value.new_since);
            badge.hidden = false;
        }
        firstVisitCheck = false;
        localStorage.setItem('last_visit_ts', String(Date.now()));
    }
    if (collectors.status === 'fulfilled') {
        const enabled = collectors.value.filter(row => row.status !== 'disabled');
        const working = enabled.filter(row => row.status === 'ok').length;
        waiting = enabled.some(row => row.status === 'waiting');
        byId('metric-sources').textContent = `${working} / ${enabled.length}`;
        byId('collector-list').replaceChildren(...collectors.value.map(renderCollector));
        const available = new Set(sources.status === 'fulfilled' ? sources.value : []);
        for (const row of enabled) available.add(row.source);
        const options = [...available].map(value => [value, labels[value] ?? value]);
        options.sort((a, b) => a[1].localeCompare(b[1], 'ru'));
        replaceOptions(fields.source, options, 'Все биржи');
    } else if (byId('metric-sources').textContent === '—') {
        waiting = false;
        byId('collector-list').replaceChildren(element('li', '', 'Состояние источников недоступно'));
    }
}

function listSaved() {
    return readJSON('saved_searches', {});
}

function renderSaved(selected = '') {
    savedSelect.replaceChildren(new Option('Сохранённые поиски', ''));
    for (const name of Object.keys(listSaved())) savedSelect.add(new Option(name, name));
    savedSelect.value = selected;
    byId('delete-search').disabled = !savedSelect.value;
}

function applyFilters() {
    clearTimeout(searchTimer);
    updateMobileOptions();
    loadOrders();
}

for (const button of chipButtons) {
    button.addEventListener('click', () => {
        const name = button.dataset.chip;
        if (chips.has(name)) chips.delete(name);
        else chips.add(name);
        renderChips();
        applyFilters();
    });
}

byId('save-search').addEventListener('click', () => {
    byId('saved-name').value = savedSelect.value;
    dialog.showModal();
});
byId('cancel-save').addEventListener('click', () => dialog.close());
byId('save-form').addEventListener('submit', event => {
    event.preventDefault();
    const name = byId('saved-name').value.trim();
    if (!name) return;
    const saved = { ...listSaved(), [name]: { ...getFilters(), chips: [...chips] } };
    localStorage.setItem('saved_searches', JSON.stringify(saved));
    renderSaved(name);
    dialog.close();
});
byId('delete-search').addEventListener('click', () => {
    const saved = listSaved();
    delete saved[savedSelect.value];
    localStorage.setItem('saved_searches', JSON.stringify(saved));
    renderSaved();
});
savedSelect.addEventListener('change', () => {
    byId('delete-search').disabled = !savedSelect.value;
    const saved = listSaved()[savedSelect.value];
    if (!saved) return;
    setFilters(saved);
    chips = new Set(saved.chips || []);
    renderChips();
    applyFilters();
});

byId('filters').addEventListener('submit', event => {
    event.preventDefault();
    applyFilters();
});
byId('filters').addEventListener('reset', event => {
    event.preventDefault();
    setFilters({});
    chips.clear();
    renderChips();
    renderSaved();
    applyFilters();
});
fields.q.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(applyFilters, 280);
});
for (const [name, field] of Object.entries(fields)) {
    if (name !== 'q') field.addEventListener('change', applyFilters);
}
more.addEventListener('click', () => loadOrders({ append: true }));
refresh.addEventListener('click', () => {
    feedRequest = undefined;
    applyFilters();
    loadMeta();
});

renderSaved();
loadMeta().then(() => loadOrders());
setInterval(async () => {
    if (document.hidden) return;
    feedRequest = undefined;
    await loadMeta();
    if (offset <= PAGE_SIZE) await loadOrders({ silent: true });
}, feedUrl ? 60000 : 15000);
