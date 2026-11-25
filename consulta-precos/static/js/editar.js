/* Atualizar preço / editar produto. */
(function () {
  'use strict';
  const { api, toast, esc, reais, dataHora, validarCodigo, lerPreco, marcarErros, confirmar } = App;
  const $ = (id) => document.getElementById(id);
  const formPreco = $('form-preco');
  const formDados = $('form-dados');
  let produto = null;
  const modoEdicao = !!window.PRODUTO_ID;
  const podeAlterarPreco = !!$('novo-preco'); // campo só existe para administradores

  function mostrar(p) {
    produto = p;
    $('etapa-busca').hidden = true;
    $('etapa-edicao').hidden = false;
    $('subtitulo-editar').textContent = podeAlterarPreco
      ? 'Digite o novo preço e confirme. A alteração fica registrada no histórico.'
      : 'Edite os dados do produto. O preço só pode ser alterado por um administrador.';
    $('ed-nome').textContent = p.nome;
    $('ed-codigo').textContent = `Código ${p.codigo_barras}${p.categoria ? ' · ' + p.categoria : ''}`;
    $('ed-atualizado').textContent = `Última atualização: ${dataHora(p.atualizado_em)}`;
    $('ed-preco-atual').textContent = reais(p.preco_centavos);
    $('ed-ver-historico').href = '/historico?codigo=' + encodeURIComponent(p.codigo_barras);
    if (podeAlterarPreco) { $('novo-preco').value = ''; $('ed-variacao').textContent = ''; }
    ['codigo_barras', 'nome', 'categoria', 'marca', 'descricao'].forEach((c) => { formDados.elements[c].value = p[c] || ''; });
    marcarErros(formPreco, {});
    marcarErros(formDados, {});
    if (!modoEdicao) {
      history.replaceState(null, '', '/alterar-preco?id=' + p.id);
      $('btn-cancelar-edicao').href = '/alterar-preco';
    }
    (podeAlterarPreco ? $('novo-preco') : formDados.elements.nome).focus();
  }

  async function carregar(id) {
    try { mostrar((await api('/api/produtos/' + id)).produto); } catch (e) { toast(e.message, 'erro'); }
  }

  // ----------------------------------------------------------- busca
  async function buscar(termo) {
    termo = (termo || '').trim();
    if (!termo) return;
    $('busca-termo').value = termo;
    const box = $('busca-resultado');
    try {
      const r = await api('/api/consulta?termo=' + encodeURIComponent(termo));
      if (r.tipo === 'produto') { box.innerHTML = ''; mostrar(r.produto); return; }
      if (r.tipo === 'lista') {
        box.innerHTML = `<div class="lista-resultados"><p class="titulo">Escolha o produto:</p>${r.produtos.map((p) => `
          <button type="button" data-id="${p.id}"><span><strong>${esc(p.nome)}</strong><br><span class="rotulo-pequeno">${esc(p.codigo_barras)}</span></span>
          <span class="preco">${esc(reais(p.preco_centavos))}</span></button>`).join('')}</div>`;
        box.querySelectorAll('[data-id]').forEach((b) => { b.onclick = () => carregar(b.dataset.id); });
        return;
      }
      const param = r.por_codigo ? `codigo=${encodeURIComponent(r.codigo)}` : `nome=${encodeURIComponent(r.termo)}`;
      box.innerHTML = `<div class="nao-encontrado"><div><h2>Produto não encontrado</h2><p>Confira o código ou o nome digitado.</p></div>
        <a class="btn btn-primario" href="/cadastrar?${param}">${App.icone('mais')} Cadastrar agora</a></div>`;
    } catch (e) { toast(e.message, 'erro'); }
  }

  $('busca-form').addEventListener('submit', (e) => { e.preventDefault(); buscar($('busca-termo').value); });
  $('btn-escanear').onclick = () => Scanner.abrir(buscar);
  if ($('ed-outro')) $('ed-outro').onclick = () => {
    if (modoEdicao) { location.href = '/alterar-preco'; return; }
    produto = null;
    history.replaceState(null, '', '/alterar-preco');
    $('etapa-edicao').hidden = true;
    $('etapa-busca').hidden = false;
    $('subtitulo-editar').textContent = 'Procure o produto pelo código de barras ou pelo nome.';
    $('busca-resultado').innerHTML = '';
    $('busca-termo').value = '';
    $('busca-termo').focus();
  };
  App.capturarLeitorFisico((codigo) => { if ($('etapa-edicao').hidden) buscar(codigo); });

  // ----------------------------------------------------------- preço (somente administradores)
  if (podeAlterarPreco) $('novo-preco').addEventListener('input', () => {
    const r = lerPreco($('novo-preco').value);
    const el = $('ed-variacao');
    if (r.erro || !produto) { el.textContent = ''; return; }
    const dif = r.centavos - produto.preco_centavos;
    const pct = (dif * 100 / produto.preco_centavos).toFixed(1).replace('.', ',');
    el.innerHTML = dif === 0 ? 'Igual ao preço atual.'
      : `${dif > 0 ? '<span class="var var-aumento">Aumento' : '<span class="var var-reducao">Redução'} de ${esc(reais(Math.abs(dif)))} (${dif > 0 ? '+' : ''}${pct}%)</span>`;
  });

  formPreco.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!podeAlterarPreco) return;
    const r = lerPreco($('novo-preco').value);
    if (r.erro) { marcarErros(formPreco, { 'novo-preco': r.erro }); return; }
    if (r.centavos === produto.preco_centavos) { marcarErros(formPreco, { 'novo-preco': 'O novo preço é igual ao atual.' }); return; }
    marcarErros(formPreco, {});
    const ok = await confirmar({
      titulo: 'Confirmar alteração de preço',
      html: `<p><strong>${esc(produto.nome)}</strong><br><span class="rotulo-pequeno">${esc(produto.codigo_barras)}</span></p>
        <div class="comparacao"><span class="antigo">${esc(reais(produto.preco_centavos))}</span> → <span>${esc(reais(r.centavos))}</span></div>
        <p class="centro">${$('ed-variacao').innerHTML}</p>`,
      confirmar: 'Sim, atualizar preço',
    });
    if (!ok) return;
    try {
      const d = await api(`/api/produtos/${produto.id}/preco`, {
        method: 'POST',
        body: { preco: $('novo-preco').value, confirmado: true, preco_atual_centavos: produto.preco_centavos },
      });
      toast(`${d.mensagem} ${d.produto.nome}: ${reais(d.produto.preco_centavos)}`, 'sucesso');
      mostrar(d.produto);
    } catch (err) {
      toast(err.message, 'erro');
      if (err.status === 409) carregar(produto.id);
    }
  });

  // ----------------------------------------------------------- dados cadastrais
  formDados.addEventListener('submit', async (e) => {
    e.preventDefault();
    const erros = {};
    const cod = validarCodigo(formDados.elements.codigo_barras.value);
    if (cod.erro) erros.codigo_barras = cod.erro;
    if (formDados.elements.nome.value.trim().length < 2) erros.nome = 'Informe o nome do produto.';
    marcarErros(formDados, erros);
    if (Object.keys(erros).length) return;
    if (cod.codigo !== produto.codigo_barras) {
      const ok = await confirmar({
        titulo: 'Alterar código de barras?',
        html: `<p>O código será alterado de <strong>${esc(produto.codigo_barras)}</strong> para <strong>${esc(cod.codigo)}</strong>.</p>`,
        confirmar: 'Alterar código',
      });
      if (!ok) return;
    }
    const corpo = {};
    ['codigo_barras', 'nome', 'categoria', 'marca', 'descricao'].forEach((c) => { corpo[c] = formDados.elements[c].value; });
    try {
      const d = await api('/api/produtos/' + produto.id, { method: 'PUT', body: corpo });
      toast(d.mensagem, 'sucesso');
      mostrar(d.produto);
      App.preencherListas();
    } catch (err) {
      marcarErros(formDados, (err.dados && err.dados.campos) || {});
      toast(err.message, 'erro');
    }
  });

  // ----------------------------------------------------------- início
  App.preencherListas();
  const id = window.PRODUTO_ID || new URLSearchParams(location.search).get('id');
  if (id) carregar(id);
  else $('busca-termo').focus();
})();
