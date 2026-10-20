(() => {
    'use strict';

    const list = document.getElementById('shop-products');
    const controls = document.querySelector('.shop-display-controls');
    const sortSelect = document.getElementById('shop-sort');
    if (!list || !controls || !sortSelect) return;

    const buttons = Array.from(controls.querySelectorAll('[data-shop-view]'));
    const products = Array.from(list.querySelectorAll('[data-product-name]'));
    const originalOrder = new Map(products.map((product, index) => [product, index]));
    const names = new Intl.Collator('en', { sensitivity: 'base', numeric: true });
    const sorts = {
        original: (a, b) => originalOrder.get(a) - originalOrder.get(b),
        'name-asc': (a, b) => names.compare(a.dataset.productName, b.dataset.productName),
        'name-desc': (a, b) => names.compare(b.dataset.productName, a.dataset.productName),
        'price-asc': (a, b) => Number(a.dataset.productPrice) - Number(b.dataset.productPrice),
        'price-desc': (a, b) => Number(b.dataset.productPrice) - Number(a.dataset.productPrice),
    };

    function readPreference(key) {
        try { return localStorage.getItem(`labmunkz.shop.${key}`); }
        catch (_) { return null; }
    }

    function savePreference(key, value) {
        // Browsing still works when private mode or browser policy blocks storage.
        try { localStorage.setItem(`labmunkz.shop.${key}`, value); }
        catch (_) { /* Keep the current page usable without persistence. */ }
    }

    function setView(value, persist = false) {
        const view = value === 'list' ? 'list' : 'grid';
        list.dataset.view = view;
        buttons.forEach(button => {
            button.setAttribute('aria-pressed', String(button.dataset.shopView === view));
        });
        if (persist) savePreference('view', view);
    }

    function setSort(value, persist = false) {
        const order = Object.hasOwn(sorts, value) ? value : 'original';
        const fragment = document.createDocumentFragment();
        [...products].sort((a, b) => sorts[order](a, b) || sorts.original(a, b))
            .forEach(product => fragment.appendChild(product));
        list.appendChild(fragment);
        sortSelect.value = order;
        if (persist) savePreference('sort', order);
    }

    buttons.forEach(button => button.addEventListener('click', () => {
        setView(button.dataset.shopView, true);
    }));
    sortSelect.addEventListener('change', () => setSort(sortSelect.value, true));
    setView(readPreference('view'));
    setSort(readPreference('sort'));
    controls.hidden = false;
})();
