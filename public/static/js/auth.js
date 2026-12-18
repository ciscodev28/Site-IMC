
document.addEventListener("DOMContentLoaded", () => {

    // Mostrar ou ocultar senhas.
    document.querySelectorAll("[data-toggle-password]")
        .forEach((botao) => {

            botao.addEventListener("click", () => {

                const campo = document.getElementById(
                    botao.dataset.togglePassword
                );

                if (!campo) return;

                const mostrando = campo.type === "text";

                campo.type = mostrando ? "password" : "text";

                botao.textContent = mostrando ? "Mostrar" : "Ocultar";

            });

        });

    // Aviso de Caps Lock.
    document.querySelectorAll('input[type="password"]')
        .forEach((campo) => {

            campo.addEventListener("keyup", (evento) => {

                const aviso = document.getElementById("avisoCapsLock");

                if (!aviso) return;

                aviso.hidden = !evento.getModifierState("CapsLock");

            });

            campo.addEventListener("blur", () => {

                const aviso = document.getElementById("avisoCapsLock");

                if (aviso) aviso.hidden = true;

            });

        });

});
