(function () {
  var KEY = 'minhas_inscricoes';
  var LINK = '/minhas-inscricoes';

  function load() {
    try { var l = JSON.parse(localStorage.getItem(KEY) || '[]'); return Array.isArray(l) ? l : []; }
    catch (e) { return []; }
  }

  function saveCurrent() {
    var d;
    try { d = JSON.parse(sessionStorage.getItem('inscricao_dados') || '{}'); } catch (e) { return; }
    if (!d || !d.__protocolo) return;
    var list = load();
    var idx = -1;
    for (var i = 0; i < list.length; i++) if (list[i].protocolo === d.__protocolo) idx = i;
    var old = idx >= 0 ? list[idx] : null;
    var dados = Object.assign({}, old ? old.dados : {});
    Object.keys(d).forEach(function (k) { if (d[k] !== '' && d[k] != null) dados[k] = d[k]; });
    var entry = {
      protocolo: d.__protocolo,
      nome: dados.NOME || '',
      cpf: dados.CPF || '',
      vaga: dados.__vaga_label || dados.VAGA || '',
      criado_em: old ? old.criado_em : new Date().toISOString(),
      dados: dados
    };
    if (idx >= 0) list[idx] = entry; else list.unshift(entry);
    try { localStorage.setItem(KEY, JSON.stringify(list.slice(0, 20))); } catch (e) {}
  }

  function css() {
    var s = document.createElement('style');
    s.textContent =
      '#ceb-burger{display:none;background:#fff;border:2px solid #e0a944;border-radius:4px;width:42px !important;min-width:42px;max-width:42px;flex:0 0 42px !important;height:38px;margin-left:auto;padding:0;cursor:pointer;align-items:center;justify-content:center;color:#b78228}' +
      '#ceb-burger svg{width:22px;height:22px}' +
      '#ceb-menu{display:none;position:fixed;right:12px;left:12px;background:#fff;border:1px solid #eee;border-radius:0 0 8px 8px;box-shadow:0 8px 20px rgba(0,0,0,.12);padding:8px;z-index:10000}' +
      '#ceb-menu.open{display:block}' +
      '#ceb-menu a{display:flex;align-items:center;gap:10px;padding:14px 12px;color:#b78228;font:700 13px "Segoe UI",Arial,sans-serif;letter-spacing:1px;text-transform:uppercase;text-decoration:none;border-radius:4px}' +
      '#ceb-menu a:active,#ceb-menu a:hover{background:#fbf3e3}' +
      '@media (max-width:768px){#ceb-burger{display:inline-flex !important}}' +
      '@media (min-width:769px){#ceb-menu{display:none !important}}';
    document.head.appendChild(s);
  }

  function header() {
    var box = document.querySelector('#cebraspe-topbar .ceb-container');
    var top = document.getElementById('cebraspe-topbar');
    if (!box || !top) return;
    var a = box.querySelector('.ceb-acomp');
    if (a) {
      a.setAttribute('href', LINK);
      a.removeAttribute('onclick');
      a.onclick = null;
      a.setAttribute('data-testid', 'btn-pagina-acompanhamento');
    }
    if (document.getElementById('ceb-burger')) return;
    var b = document.createElement('button');
    b.id = 'ceb-burger';
    b.type = 'button';
    b.setAttribute('aria-label', 'Abrir menu');
    b.setAttribute('aria-expanded', 'false');
    b.setAttribute('data-testid', 'btn-menu-hamburguer');
    b.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg>';
    var m = document.createElement('nav');
    m.id = 'ceb-menu';
    m.setAttribute('data-testid', 'menu-mobile');
    m.innerHTML = '<a href="' + LINK + '" data-testid="menu-link-acompanhamento">Página de Acompanhamento ' +
      '<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 22c0-4.4 3.6-8 8-8s8 3.6 8 8"/></svg></a>';
    b.addEventListener('click', function (e) {
      e.stopPropagation();
      var open = m.classList.toggle('open');
      m.style.top = top.getBoundingClientRect().bottom + 'px';
      b.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    document.addEventListener('click', function (e) {
      if (!m.contains(e.target)) { m.classList.remove('open'); b.setAttribute('aria-expanded', 'false'); }
    });
    box.appendChild(b);
    top.appendChild(m);
  }

  function init() { css(); header(); saveCurrent(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
  window.addEventListener('load', function () { saveCurrent(); setTimeout(saveCurrent, 1500); });
})();
