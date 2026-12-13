
document.addEventListener("DOMContentLoaded", () => {

    const canvas = document.getElementById("graficoEvolucao");
    const filtro = document.getElementById("filtroPeriodicidadeGrafico");

    if (!canvas || typeof Chart === "undefined") {
        return;
    }

    const elementoDados = document.getElementById("dadosGraficoEvolucao");

    if (!elementoDados) {
        return;
    }

    let dados;

    try {
        dados = JSON.parse(elementoDados.textContent);
    } catch (erro) {
        console.error("Erro ao carregar os dados do gráfico:", erro);
        return;
    }

    if (!dados) {
        return;
    }

    const labelsOriginais = dados.labels || [];
    const pesosOriginais = dados.pesos || [];
    const gordurasOriginais = dados.gorduras || [];
    const periodicidadesOriginais = dados.periodicidades || [];

    let grafico;

    function atualizarGrafico(periodicidadeSelecionada = "todas") {

        const indices = labelsOriginais
            .map((_, indice) => indice)
            .filter((indice) => {

                if (periodicidadeSelecionada === "todas") {
                    return true;
                }

                return periodicidadesOriginais[indice] === periodicidadeSelecionada;
            });

        const labels = indices.map((indice) => labelsOriginais[indice]);
        const pesos = indices.map((indice) => pesosOriginais[indice]);
        const gorduras = indices.map((indice) => gordurasOriginais[indice]);

        const datasets = [
            {
                label: "Peso (kg)",
                data: pesos,
                yAxisID: "y",
                tension: 0.3
            },
            {
                label: "Gordura corporal (%)",
                data: gorduras,
                yAxisID: "y1",
                tension: 0.3
            }
        ];

        // Adicionar metas ativas como linhas de referência.
        (dados.metas || []).forEach((meta) => {

            if (
                meta.concluida ||
                !["peso", "gordura"].includes(meta.tipo)
            ) {
                return;
            }

            datasets.push({
                label: "Meta: " + meta.titulo,
                data: labels.map(() => meta.valor_alvo),
                yAxisID: meta.tipo === "peso" ? "y" : "y1",
                borderDash: [6, 6],
                pointRadius: 0,
                tension: 0
            });

        });

        if (grafico) {

            grafico.data.labels = labels;
            grafico.data.datasets = datasets;
            grafico.update();

            return;
        }

        grafico = new Chart(canvas, {

            type: "line",

            data: {
                labels: labels,
                datasets: datasets
            },

            options: {
                responsive: true,
                maintainAspectRatio: true,

                interaction: {
                    mode: "index",
                    intersect: false
                },

                scales: {

                    y: {
                        type: "linear",
                        position: "left",
                        title: {
                            display: true,
                            text: "Peso (kg)"
                        }
                    },

                    y1: {
                        type: "linear",
                        position: "right",
                        title: {
                            display: true,
                            text: "Gordura corporal (%)"
                        },
                        grid: {
                            drawOnChartArea: false
                        }
                    }

                }

            }

        });

    }

    atualizarGrafico();

    if (filtro) {
        filtro.addEventListener("change", () => {
            atualizarGrafico(filtro.value);
        });
    }

});
