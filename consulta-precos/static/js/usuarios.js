/* Gerenciamento de usuários (somente administradores). */
(function () {
  'use strict';
  const { api, toast, esc, dataHora, confirmar, marcarErros } = App;
  const $ = (id) => document.getElementById(id);
  let itens = [];

  async function carregar() {
    try {
      const d = await api('/api/usuarios');
      itens = d.itens;
      $('tabela-usuarios').querySelector('tbody').innerHTML = itens.map((u) => `<tr>
          <td><strong>${esc(u.nome)}</strong>${window.USUARIO && u.id === window.USUARIO.id ? ' <span class="selo">você</span>' : ''}</td>
          <td>${esc(u.papel_descricao)}</td>
          <td>${u.ativo ? '<span class="selo selo-novo">Ativo</span>' : '<span class="selo selo-erro">Bloqueado</span>'}</td>
          <td>${esc(dataHora(u.ultimo_acesso))}</td>
          <td class="acoes">
            <button class="btn btn-secundario btn-pequeno" data-senha="${u.id}">Redefinir senha</button>
            <button class="btn btn-secundario btn-pequeno" data-papel="${u.id}">${u.papel === 'admin' ? 'Tornar funcionário' : 'Tornar administrador'}</button>
            <button class="btn btn-secundario btn-pequeno" data-ativo="${u.id}">${u.ativo ? 'Bloquear' : 'Desbloquear'}</button>
          </td></tr>`).join('');
    } catch (e) { toast(e.message, 'erro'); }
  }

  async function atualizar(id, corpo, msg) {
    try {
      const d = await api('/api/usuarios/' + id, { method: 'PUT', body: corpo });
      toast(msg || d.mensagem, 'sucesso');
      carregar();
    } catch (e) { toast(e.message, 'erro'); }
  }

  $('tabela-usuarios').addEventListener('click', async (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    const u = itens.find((x) => String(x.id) === (b.dataset.senha || b.dataset.papel || b.dataset.ativo));
    if (!u) return;
    if (b.dataset.senha) {
      const ok = await confirmar({
        titulo: `Redefinir senha de ${u.nome}`,
        html: '<div class="campo"><label for="nova-senha-usuario">Nova senha (mínimo 6 caracteres)</label><input id="nova-senha-usuario" type="password" autocomplete="new-password"></div>',
        confirmar: 'Salvar senha',
      });
      const senha = document.getElementById('nova-senha-usuario').value;
      if (ok) atualizar(u.id, { senha }, 'Senha redefinida.');
    } else if (b.dataset.papel) {
      const novo = u.papel === 'admin' ? 'funcionario' : 'admin';
      if (await confirmar({ titulo: 'Alterar tipo de usuário?', html: `<p><strong>${esc(u.nome)}</strong> passará a ser <strong>${novo === 'admin' ? 'Administrador' : 'Funcionário'}</strong>.</p>` })) {
        atualizar(u.id, { papel: novo });
      }
    } else if (b.dataset.ativo) {
      if (await confirmar({ titulo: u.ativo ? 'Bloquear usuário?' : 'Desbloquear usuário?', html: `<p>${u.ativo ? 'O usuário não conseguirá mais entrar no sistema.' : 'O usuário voltará a ter acesso.'}</p>`, perigo: u.ativo })) {
        atualizar(u.id, { ativo: !u.ativo });
      }
    }
  });

  $('form-usuario').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const d = await api('/api/usuarios', { method: 'POST', body: { nome: $('u-nome').value, senha: $('u-senha').value, papel: $('u-papel').value } });
      toast(d.mensagem, 'sucesso');
      e.target.reset();
      marcarErros(e.target, {});
      carregar();
    } catch (err) {
      marcarErros(e.target, (err.dados && err.dados.campos) || {});
      toast(err.message, 'erro');
    }
  });

  carregar();
})();
