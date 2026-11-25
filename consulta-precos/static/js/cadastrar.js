/* Cadastro de produto. */
(function () {
  'use strict';
  const { api, toast, esc, reais, validarCodigo, lerPreco, marcarErros } = App;
  const form = document.getElementById('form-produto');
  const campo = (n) => form.elements[n];

  const params = new URLSearchParams(location.search);
  if (params.get('codigo')) campo('codigo_barras').value = params.get('codigo');
  if (params.get('nome')) campo('nome').value = params.get('nome');
  (campo('codigo_barras').value ? campo('nome') : campo('codigo_barras')).focus();
  App.preencherListas();

  async function verificarCodigo() {
    const v = campo('codigo_barras').value.trim();
    if (!v) return true;
    const r = validarCodigo(v);
    if (r.erro) { marcarErros(form, { codigo_barras: r.erro }); return false; }
    try {
      const d = await api('/api/produtos/codigo/' + encodeURIComponent(r.codigo));
      const alvo = form.querySelector('[data-erro="codigo_barras"]');
      alvo.innerHTML = `Este código já está cadastrado: <strong>${esc(d.produto.nome)}</strong> (${esc(reais(d.produto.preco_centavos))}). <a href="/produtos/${d.produto.id}/editar">Editar este produto</a>`;
      alvo.closest('.campo').classList.add('invalido');
      return false;
    } catch (e) {
      if (e.status === 404) {
        const alvo = form.querySelector('[data-erro="codigo_barras"]');
        alvo.textContent = '';
        alvo.closest('.campo').classList.remove('invalido');
        return true;
      }
      return true; // outros erros: o servidor validará no envio
    }
  }

  campo('codigo_barras').addEventListener('change', verificarCodigo);
  // Leitor físico no campo de código: o Enter final não deve enviar o formulário
  campo('codigo_barras').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); verificarCodigo().then((ok) => ok && campo('nome').focus()); }
  });
  document.getElementById('btn-escanear-cadastro').onclick = () => Scanner.abrir((codigo) => {
    campo('codigo_barras').value = codigo;
    verificarCodigo().then((ok) => ok && campo('nome').focus());
  });

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const erros = {};
    const cod = validarCodigo(campo('codigo_barras').value);
    if (cod.erro) erros.codigo_barras = cod.erro;
    if (campo('nome').value.trim().length < 2) erros.nome = 'Informe o nome do produto.';
    const preco = lerPreco(campo('preco').value);
    if (preco.erro) erros.preco = preco.erro;
    marcarErros(form, erros);
    if (Object.keys(erros).length) return;

    const btn = form.querySelector('[type="submit"]');
    btn.disabled = true;
    try {
      const d = await api('/api/produtos', {
        method: 'POST',
        body: {
          codigo_barras: cod.codigo, nome: campo('nome').value, preco: campo('preco').value,
          categoria: campo('categoria').value, marca: campo('marca').value, descricao: campo('descricao').value,
        },
      });
      toast(d.mensagem, 'sucesso');
      form.hidden = true;
      document.getElementById('sucesso').hidden = false;
      document.getElementById('sucesso-texto').innerHTML =
        `<strong>${esc(d.produto.nome)}</strong><br>${esc(d.produto.codigo_barras)} · <strong>${esc(reais(d.produto.preco_centavos))}</strong><br>Já está disponível para consulta.`;
      document.getElementById('sucesso-ver').href = '/consultar?termo=' + encodeURIComponent(d.produto.codigo_barras);
      document.getElementById('sucesso-novo').focus();
    } catch (err) {
      marcarErros(form, (err.dados && err.dados.campos) || {});
      toast(err.message, 'erro');
    } finally {
      btn.disabled = false;
    }
  });

  document.getElementById('sucesso-novo').onclick = () => {
    const categoria = campo('categoria').value;
    form.reset();
    campo('categoria').value = categoria; // agiliza cadastros em sequência da mesma seção
    App.preencherListas();
    history.replaceState(null, '', '/cadastrar');
    document.getElementById('sucesso').hidden = true;
    form.hidden = false;
    campo('codigo_barras').focus();
  };
})();
