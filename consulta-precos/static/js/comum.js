/* Funções compartilhadas por todas as páginas. */
(function () {
  'use strict';

  // ---------------------------------------------------------------- ícones
  const PATHS = {
    editar: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    lixo: '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/>',
    olho: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    historico: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/>',
    download: '<path d="M12 4v12"/><path d="m7 11 5 5 5-5"/><path d="M4 20h16"/>',
    restaurar: '<path d="M3 12a9 9 0 1 0 9-9"/><path d="M3 4v5h5"/>',
    etiqueta: '<path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
    mais: '<path d="M12 5v14M5 12h14"/>',
    alerta: '<path d="M12 3 2 21h20z"/><path d="M12 10v5M12 18h.01"/>',
    grafico: '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>',
    check: '<path d="M20 6 9 17l-5-5"/>',
    cima: '<path d="m6 15 6-6 6 6"/>',
    baixo: '<path d="m6 9 6 6 6-6"/>',
  };
  function icone(nome, classe) {
    return `<svg class="${classe || 'ic'}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PATHS[nome] || ''}</svg>`;
  }

  // ---------------------------------------------------------------- formatação
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function reais(centavos, comSimbolo = true) {
    if (centavos === null || centavos === undefined) return '–';
    const neg = centavos < 0;
    const s = (Math.abs(centavos) / 100).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return (neg ? '-' : '') + (comSimbolo ? 'R$ ' : '') + s;
  }

  function dataHora(iso, soData = false) {
    if (!iso) return '–';
    const [d, h] = iso.split(' ');
    const [a, m, dia] = d.split('-');
    return soData ? `${dia}/${m}/${a}` : `${dia}/${m}/${a} ${(h || '').slice(0, 5)}`;
  }

  function variacao(item, soPercentual = false) {
    if (item.preco_anterior_centavos === null || item.preco_anterior_centavos === undefined) {
      return '<span class="var var-neutro">Preço inicial</span>';
    }
    const dif = item.diferenca_centavos;
    const p = item.percentual === null ? '' : `${item.percentual > 0 ? '+' : ''}${String(item.percentual.toFixed(1)).replace('.', ',')}%`;
    const txt = soPercentual ? p : `${reais(dif)}${p ? ` (${p})` : ''}`;
    if (dif > 0) return `<span class="var var-aumento" title="Aumento">${icone('cima', 'ic ic-sm')}${txt}</span>`;
    if (dif < 0) return `<span class="var var-reducao" title="Redução">${icone('baixo', 'ic ic-sm')}${txt}</span>`;
    return '<span class="var var-neutro">Sem alteração</span>';
  }

  const ORIGENS = { cadastro: 'Cadastro', alteracao: 'Alteração', importacao: 'Importação' };

  // ---------------------------------------------------------------- validação (espelha o back-end)
  function digitoGtin(corpo) {
    let total = 0;
    [...corpo].reverse().forEach((ch, i) => { total += Number(ch) * (i % 2 === 0 ? 3 : 1); });
    return (10 - (total % 10)) % 10;
  }

  function validarCodigo(valor) {
    const c = String(valor || '').replace(/[\s.\-]/g, '');
    if (!c) return { erro: 'Informe o código de barras.' };
    if (!/^\d+$/.test(c)) return { erro: 'O código de barras deve conter apenas números.' };
    if ([8, 12, 13, 14].includes(c.length)) {
      if (digitoGtin(c.slice(0, -1)) !== Number(c.slice(-1))) return { erro: `Código inválido: o dígito verificador não confere (${c.length} dígitos). Confira a digitação.` };
      return { codigo: c };
    }
    if (c.length >= 3 && c.length <= 7) return { codigo: c };
    return { erro: 'Código inválido: use EAN-13, EAN-8, UPC-A ou código interno de 3 a 7 dígitos.' };
  }

  function lerPreco(valor) {
    let t = String(valor ?? '').trim().replace(/R\$/i, '').replace(/\s/g, '');
    if (!t) return { erro: 'Informe o preço.' };
    if (t.startsWith('-')) return { erro: 'O preço não pode ser negativo.' };
    if (!/^[\d.,]+$/.test(t)) return { erro: 'Preço inválido. Use apenas números, ex.: 6,99' };
    if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
    else if ((t.match(/\./g) || []).length > 1) t = t.replace(/\./g, '');
    const n = Number(t);
    if (!isFinite(n)) return { erro: 'Preço inválido.' };
    const centavos = Math.round(n * 100);
    if (centavos <= 0) return { erro: 'O preço deve ser maior que zero.' };
    if (centavos > 100000000) return { erro: 'Preço acima do limite permitido.' };
    return { centavos };
  }

  // ---------------------------------------------------------------- API
  async function api(url, opcoes = {}) {
    const op = { method: 'GET', credentials: 'same-origin', ...opcoes, headers: { 'X-Requested-With': 'fetch', ...(opcoes.headers || {}) } };
    if (op.body && !(op.body instanceof FormData) && typeof op.body !== 'string') {
      op.headers['Content-Type'] = 'application/json';
      op.body = JSON.stringify(op.body);
    }
    let resp;
    try {
      resp = await fetch(url, op);
    } catch (e) {
      const err = new Error('Sem conexão com o sistema. Verifique se o programa está aberto no computador.');
      err.rede = true;
      throw err;
    }
    let dados = {};
    try { dados = await resp.json(); } catch (_) { /* resposta sem JSON */ }
    if (resp.status === 401 && (dados.login || dados.configurar) && !location.pathname.startsWith('/entrar')) {
      location.href = dados.configurar ? '/configurar' : '/entrar?proximo=' + encodeURIComponent(location.pathname + location.search);
    }
    if (resp.status === 403 && dados.trocar_senha) location.href = '/trocar-senha';
    if (!resp.ok || dados.ok === false) {
      const err = new Error(dados.erro || `Erro ${resp.status}`);
      err.status = resp.status;
      err.dados = dados;
      throw err;
    }
    return dados;
  }

  // ---------------------------------------------------------------- mensagens
  function toast(msg, tipo = 'info', ms) {
    const box = document.getElementById('toasts');
    const el = document.createElement('div');
    el.className = `toast ${tipo}`;
    el.setAttribute('role', tipo === 'erro' ? 'alert' : 'status');
    el.innerHTML = `<span>${esc(msg)}</span><button aria-label="Fechar">×</button>`;
    el.querySelector('button').onclick = () => el.remove();
    box.appendChild(el);
    setTimeout(() => el.remove(), ms || (tipo === 'erro' ? 7000 : 3500));
  }

  /** Modal de confirmação. Resolve true/false. */
  function confirmar({ titulo, html, confirmar: rotulo = 'Confirmar', perigo = false, exigirTexto = null }) {
    const modal = document.getElementById('modal-confirmar');
    const btnOk = modal.querySelector('[data-acao="confirmar"]');
    const btnCancel = modal.querySelector('[data-acao="cancelar"]');
    document.getElementById('modal-confirmar-titulo').textContent = titulo;
    const corpo = document.getElementById('modal-confirmar-corpo');
    corpo.innerHTML = html || '';
    let input = null;
    if (exigirTexto) {
      corpo.insertAdjacentHTML('beforeend', `<div class="campo" style="margin-top:14px"><label for="confirmar-texto">Digite <strong>${esc(exigirTexto)}</strong> para confirmar</label><input id="confirmar-texto" autocomplete="off"></div>`);
      input = corpo.querySelector('#confirmar-texto');
    }
    btnOk.textContent = rotulo;
    btnOk.className = 'btn ' + (perigo ? 'btn-perigo' : 'btn-primario');
    btnOk.disabled = !!exigirTexto;
    modal.hidden = false;
    (input || btnOk).focus();
    return new Promise((resolve) => {
      const fim = (v) => {
        modal.hidden = true;
        btnOk.onclick = btnCancel.onclick = modal.onclick = document.onkeydown = null;
        if (input) input.oninput = null;
        resolve(v);
      };
      if (input) input.oninput = () => { btnOk.disabled = input.value.trim().toUpperCase() !== exigirTexto; };
      btnOk.onclick = () => fim(exigirTexto ? (input.value.trim().toUpperCase() === exigirTexto ? input.value.trim().toUpperCase() : false) : true);
      btnCancel.onclick = () => fim(false);
      modal.onclick = (e) => { if (e.target === modal) fim(false); };
      document.onkeydown = (e) => {
        if (e.key === 'Escape') fim(false);
        if (e.key === 'Enter' && !btnOk.disabled && document.activeElement !== btnCancel) { e.preventDefault(); btnOk.click(); }
      };
    });
  }

  function marcarErros(form, campos) {
    form.querySelectorAll('.campo').forEach((c) => c.classList.remove('invalido'));
    form.querySelectorAll('[data-erro]').forEach((e) => { e.textContent = ''; });
    let primeiro = null;
    Object.entries(campos || {}).forEach(([nome, msg]) => {
      const alvo = form.querySelector(`[data-erro="${nome}"]`);
      if (!alvo) return;
      alvo.textContent = msg;
      const campo = alvo.closest('.campo');
      campo && campo.classList.add('invalido');
      if (!primeiro) primeiro = campo && campo.querySelector('input,select,textarea');
    });
    if (primeiro) primeiro.focus();
  }

  function debounce(fn, ms = 300) {
    let t;
    return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
  }

  function paginacao(el, dados, irPara) {
    if (!dados || dados.total === 0) { el.innerHTML = ''; return; }
    const ini = (dados.pagina - 1) * dados.por_pagina + 1;
    const fim = Math.min(dados.total, dados.pagina * dados.por_pagina);
    el.innerHTML = `<span class="rotulo-pequeno">Mostrando ${ini}–${fim} de ${dados.total.toLocaleString('pt-BR')}</span>
      <div class="botoes-linha">
        <button class="btn btn-secundario btn-pequeno" data-p="${dados.pagina - 1}" ${dados.pagina <= 1 ? 'disabled' : ''}>‹ Anterior</button>
        <span class="rotulo-pequeno" style="align-self:center">Página ${dados.pagina} de ${dados.paginas}</span>
        <button class="btn btn-secundario btn-pequeno" data-p="${dados.pagina + 1}" ${dados.pagina >= dados.paginas ? 'disabled' : ''}>Próxima ›</button>
      </div>`;
    el.querySelectorAll('[data-p]').forEach((b) => { b.onclick = () => irPara(Number(b.dataset.p)); });
  }

  async function preencherListas() {
    try {
      const [cats, marcas] = await Promise.all([api('/api/categorias'), api('/api/marcas')]);
      const lc = document.getElementById('lista-categorias');
      const lm = document.getElementById('lista-marcas');
      if (lc) lc.innerHTML = cats.itens.map((c) => `<option value="${esc(c.nome)}">`).join('');
      if (lm) lm.innerHTML = marcas.itens.map((m) => `<option value="${esc(m.nome)}">`).join('');
      return cats.itens;
    } catch (_) { return []; }
  }

  /**
   * Leitores físicos de código de barras funcionam como teclado: digitam os
   * números muito rápido e terminam com Enter. Quando o foco NÃO está em um
   * campo de texto, capturamos essa sequência e entregamos ao callback.
   */
  function capturarLeitorFisico(callback) {
    let buffer = '';
    let ultimo = 0;
    document.addEventListener('keydown', (e) => {
      const alvo = e.target;
      const emCampo = alvo && (alvo.tagName === 'INPUT' || alvo.tagName === 'TEXTAREA' || alvo.tagName === 'SELECT' || alvo.isContentEditable);
      if (emCampo || e.ctrlKey || e.altKey || e.metaKey) return;
      if (!document.getElementById('modal-confirmar').hidden) return;
      const agora = Date.now();
      if (agora - ultimo > 80) buffer = '';
      ultimo = agora;
      if (e.key === 'Enter') {
        if (buffer.length >= 3) { e.preventDefault(); callback(buffer); }
        buffer = '';
      } else if (/^\d$/.test(e.key)) {
        buffer += e.key;
      }
    });
  }

  // ---------------------------------------------------------------- menu e operador
  document.addEventListener('DOMContentLoaded', () => {
    const btn = document.getElementById('abrir-menu');
    const fundo = document.getElementById('sidebar-fundo');
    if (btn) btn.onclick = () => document.body.classList.toggle('menu-aberto');
    if (fundo) fundo.onclick = () => document.body.classList.remove('menu-aberto');
    const modalSenha = document.getElementById('modal-senha');
    const btnSenha = document.getElementById('btn-trocar-senha');
    if (modalSenha && btnSenha) {
      const fechar = () => { modalSenha.hidden = true; document.getElementById('form-senha').reset(); };
      btnSenha.onclick = () => { modalSenha.hidden = false; document.getElementById('senha-atual').focus(); };
      modalSenha.querySelector('[data-fechar-senha]').onclick = fechar;
      document.getElementById('form-senha').addEventListener('submit', async (e) => {
        e.preventDefault();
        const v = (id) => document.getElementById(id).value;
        if (v('senha-nova') !== v('senha-nova2')) { toast('As senhas novas não conferem.', 'erro'); return; }
        try {
          const d = await api('/api/auth/senha', { method: 'POST', body: { senha_atual: v('senha-atual'), senha_nova: v('senha-nova'), senha_confirmacao: v('senha-nova2') } });
          toast(d.mensagem, 'sucesso');
          fechar();
        } catch (err) { toast(err.message, 'erro'); }
      });
    }
  });

  window.App = { api, toast, confirmar, esc, reais, dataHora, variacao, validarCodigo, lerPreco, marcarErros, debounce, paginacao, preencherListas, capturarLeitorFisico, icone, ORIGENS };
})();
