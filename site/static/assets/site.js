// quran-pm website: the install picker (ItqanDS Tabs) and the copy buttons (ItqanDS Button). No dependencies; the pages work
// without it (every install command is in the page, only the inactive ones are hidden).
(function () {
  'use strict';

  var html = document.documentElement;
  var ar = html.lang === 'ar';
  var COPY = ar ? 'انسخ' : 'Copy';
  var COPIED = ar ? 'نُسخ' : 'Copied';

  // Copies text and says so on the button (its label span, so an ItqanDS Button keeps its icon).
  function copyText(text, button) {
    var label = button.querySelector('.copy-label') || button;
    function done() {
      label.textContent = COPIED;
      setTimeout(function () {
        label.textContent = COPY;
      }, 1600);
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(done, function () {});
    }
  }

  // Install picker: an ARIA tablist; arrow keys move between tabs (mirrored in Arabic).
  document.querySelectorAll('[data-install]').forEach(function (root) {
    var tabs = Array.prototype.slice.call(root.querySelectorAll('[role="tab"]'));
    var panels = Array.prototype.slice.call(root.querySelectorAll('[role="tabpanel"]'));

    function select(i, focus) {
      tabs.forEach(function (t, j) {
        var on = i === j;
        t.setAttribute('aria-selected', on ? 'true' : 'false');
        t.classList.toggle('is-on', on); // ItqanDS Tabs state
        t.tabIndex = on ? 0 : -1;
        panels[j].hidden = !on;
      });
      if (focus) tabs[i].focus();
    }

    tabs.forEach(function (tab, i) {
      tab.addEventListener('click', function () {
        select(i, false);
      });
      tab.addEventListener('keydown', function (e) {
        var next = ar ? 'ArrowLeft' : 'ArrowRight';
        var prev = ar ? 'ArrowRight' : 'ArrowLeft';
        var k = e.key;
        var n = tabs.length;
        if (k === next) select((i + 1) % n, true);
        else if (k === prev) select((i - 1 + n) % n, true);
        else if (k === 'Home') select(0, true);
        else if (k === 'End') select(n - 1, true);
        else return;
        e.preventDefault();
      });
    });
    root.classList.add('is-ready');
    select(0, false);
  });

  // Buttons that copy a nearby command: data-copy="<selector inside the closest [data-copy-scope]>".
  document.querySelectorAll('[data-copy]').forEach(function (button) {
    button.addEventListener('click', function () {
      var scope = button.closest('[data-copy-scope]') || document;
      var target = scope.querySelector('[role="tabpanel"]:not([hidden]) ' + button.dataset.copy) ||
        scope.querySelector(button.dataset.copy);
      if (target) copyText(target.textContent.trim(), button);
    });
  });

  // Docs: on a phone the section menu starts folded, so the page opens on its content.
  var menu = document.querySelector('.docs-nav details');
  if (menu && window.matchMedia('(max-width: 860px)').matches) menu.open = false;

  // Docs: a copy button on every code block.
  document.querySelectorAll('.prose pre').forEach(function (pre) {
    var wrap = document.createElement('div');
    wrap.className = 'pre-wrap';
    pre.parentNode.insertBefore(wrap, pre);
    wrap.appendChild(pre);
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'uui uui-btn uui-btn--sm uui-btn--secondary copy';
    b.innerHTML = '<span class="copy-label"></span>';
    b.firstChild.textContent = COPY;
    b.addEventListener('click', function () {
      copyText(pre.textContent.replace(/\n$/, ''), b);
    });
    wrap.appendChild(b);
  });
})();
