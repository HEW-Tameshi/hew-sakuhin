
document.addEventListener("DOMContentLoaded", () => {

    /* チャット履歴カード */

    const historyCards = document.querySelectorAll(".history-card");

    historyCards.forEach(card => {

        card.addEventListener("click", () => {

            const title = card.querySelector("h2").textContent;

            /* 選択したチャットのタイトルを保存 */
            sessionStorage.setItem("selectedChatTitle", title);

        });

    });

});
