
document.addEventListener("DOMContentLoaded", () => {

    const canvas = document.getElementById("graficoEvolucao");

    if (!canvas || typeof Chart === "undefined") {
        return;
    }

    // Buscar os dados enviados pelo Flask.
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

    const datasets = [
        {
            label: "Peso (kg)",
            data: dados.pesos || [],
            yAxisID: "y",
            tension: 0.3
        },
        {
            label: "Gordura corporal (%)",
            data: dados.gorduras || [],
            yAxisID: "y1",
            tension: 0.3
        }
    ];

    // Adicionar as metas como linhas de referência.
    (dados.metas || []).forEach((meta) => {

        if (
            meta.concluida ||
            !["peso", "gordura"].includes(meta.tipo)
        ) {
            return;
        }

        datasets.push({
            label: "Meta: " + meta.titulo,
            data: (dados.labels || []).map(() => meta.valor_alvo),
            yAxisID: meta.tipo === "peso" ? "y" : "y1",
            borderDash: [6, 6],
            pointRadius: 0,
            tension: 0
        });

    });

    new Chart(canvas, {

        type: "line",

        data: {
            labels: dados.labels || [],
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

});
