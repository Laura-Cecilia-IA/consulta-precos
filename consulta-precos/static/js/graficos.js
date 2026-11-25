/* Gráficos (Chart.js) usados no histórico e nos detalhes do produto. */
(function () {
  'use strict';
  const COR = { primaria: '#2463d6', aumento: '#c2362f', reducao: '#16794a', grade: '#eceff3', texto: '#5d6878' };
  const instancias = {};
  if (window.Chart) {
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    Chart.defaults.color = COR.texto;
  }

  function desenhar(id, config) {
    if (!window.Chart) return null;
    if (instancias[id]) instancias[id].destroy();
    const el = document.getElementById(id);
    if (!el) return null;
    instancias[id] = new Chart(el, config);
    return instancias[id];
  }

  const brl = (v) => 'R$ ' + Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  function evolucao(id, itens) {
    const pontos = itens.map((h) => ({ x: App.dataHora(h.criado_em), y: h.preco_novo_centavos / 100 }));
    return desenhar(id, {
      type: 'line',
      data: {
        labels: pontos.map((p) => p.x),
        datasets: [{ label: 'Preço', data: pontos.map((p) => p.y), borderColor: COR.primaria, backgroundColor: 'rgba(36,99,214,.08)', fill: true, stepped: true, pointRadius: 4, pointHoverRadius: 6, borderWidth: 2 }],
      },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => brl(c.parsed.y) } } },
        scales: { y: { ticks: { callback: brl }, grid: { color: COR.grade } }, x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } } },
      },
    });
  }

  function tipos(id, aumentos, reducoes) {
    return desenhar(id, {
      type: 'bar',
      data: { labels: ['Aumentos', 'Reduções'], datasets: [{ data: [aumentos, reducoes], backgroundColor: [COR.aumento, COR.reducao], borderRadius: 6, maxBarThickness: 90 }] },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: COR.grade } }, x: { grid: { display: false } } },
      },
    });
  }

  function maiores(id, itens, aoClicar) {
    const nomes = itens.map((i) => (i.nome_produto.length > 32 ? i.nome_produto.slice(0, 30) + '…' : i.nome_produto));
    return desenhar(id, {
      type: 'bar',
      data: {
        labels: nomes,
        datasets: [{ data: itens.map((i) => Number(i.maior_percentual_abs.toFixed(1))), backgroundColor: itens.map((i) => (i.variacao_total_centavos >= 0 ? COR.aumento : COR.reducao)), borderRadius: 4 }],
      },
      options: {
        indexAxis: 'y', responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false }, tooltip: { callbacks: { title: (c) => itens[c[0].dataIndex].nome_produto, label: (c) => `Maior variação: ${String(c.parsed.x).replace('.', ',')}% · ${itens[c.dataIndex].alteracoes} alteração(ões)` } } },
        scales: { x: { beginAtZero: true, ticks: { callback: (v) => v + '%' }, grid: { color: COR.grade } }, y: { grid: { display: false } } },
        onClick: (_e, el) => { if (el.length && aoClicar) aoClicar(itens[el[0].index]); },
      },
    });
  }

  window.Graficos = { evolucao, tipos, maiores };
})();
